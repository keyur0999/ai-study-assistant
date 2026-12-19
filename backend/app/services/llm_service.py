"""Configurable LLM service: Gemini REST, OpenAI REST, and honest local fallback."""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.services.retrieval_service import RetrievedChunk

logger = logging.getLogger(__name__)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-zA-Z0-9]+")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "can", "will", "into", "about", "what",
        "when", "where", "which", "who", "why", "how", "does", "did", "your", "their",
        "there", "these", "those", "been", "being", "than", "then", "also", "more",
        "most", "some", "such", "only", "very", "just", "over", "under", "between",
        "through", "using", "used", "each", "other", "both", "many", "much", "they",
    }
)


def extract_json_block(raw: str) -> dict[str, Any]:
    """Extract and parse JSON from an LLM response (handles fenced ```json blocks)."""
    text = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def _content_words(text: str) -> set[str]:
    return {
        w.lower()
        for w in _WORD_RE.findall(text)
        if len(w) >= 3 and w.lower() not in _STOPWORDS
    }


def _extract_topic_from_text(text: str, fallback: str = "Core Concepts") -> str:
    # Prefer short capitalized heading lines if present
    for line in text.splitlines()[:3]:
        cleaned = line.strip(" #:-•*0123456789.")
        if 3 <= len(cleaned) <= 50 and len(cleaned.split()) <= 6:
            return cleaned.title()
    words = [
        w.lower()
        for w in _WORD_RE.findall(text)
        if len(w) >= 4 and w.lower() not in _STOPWORDS
    ]
    if not words:
        return fallback
    top = [w for w, _ in Counter(words).most_common(2)]
    return " & ".join(t.title() for t in top)


class LLMService:
    """Calls Gemini/OpenAI REST APIs or runs honest extractive local fallbacks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def provider(self) -> str:
        return self.settings.effective_ai_provider()

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_mode: bool = False,
    ) -> tuple[str, str]:
        """Return (text, provider_used). Raises RuntimeError if configured external call fails."""
        provider = self.provider
        if provider == "gemini":
            return self._call_gemini(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                json_mode=json_mode,
            ), "gemini"
        if provider == "openai":
            return self._call_openai(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                json_mode=json_mode,
            ), "openai"
        raise RuntimeError("No external LLM provider configured.")

    def answer_grounded(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        difficulty_level: str = "intermediate",
        query_mode: str = "qa",
        target_pages: list[int] | None = None,
    ) -> tuple[str, str]:
        """Generate a grounded RAG answer citing [n] indices from retrieved chunks."""
        context_block = "\n\n".join(
            f"[{c.index}] Source: {c.document_title} (Page {c.page_number})\n{c.text}"
            for c in chunks
        )
        mode_instruction = ""
        if query_mode == "overview":
            mode_instruction = (
                "5. The student asked for an overview/summary of the document. Organize your "
                "response clearly by topic/page covering all provided passages with inline [n] citations.\n"
            )
        elif query_mode == "page":
            pages_label = ", ".join(str(p) for p in (target_pages or [])) or "the requested page"
            mode_instruction = (
                f"5. The student specifically asked to explain page(s) {pages_label}. Break down every "
                "concept, definition, and example shown on those page(s) with inline [n] citations.\n"
            )

        system_prompt = (
            "You are an accurate AI Study Assistant tutor. Answer the student's question "
            "using ONLY the provided context passages. "
            "Rules:\n"
            "1. Cite supporting passages inline using bracket numbers like [1] or [2].\n"
            "2. Never invent facts, page numbers, or citations that are not in the context.\n"
            "3. If the context does not contain enough information to answer the question, "
            "state clearly that the uploaded material does not contain enough information.\n"
            f"4. Adapt explanation depth for a {difficulty_level} learner.\n"
            f"{mode_instruction}"
        )
        user_prompt = (
            f"Context passages:\n{context_block}\n\n"
            f"Student question: {question}\n\n"
            "Provide a clear, grounded explanation with inline citations [n]."
        )

        if self.provider != "local":
            try:
                return self.generate_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.2,
                )
            except Exception as exc:
                logger.warning("LLM answer failed (%s); falling back to local synthesis.", exc)

        return (
            self._local_grounded_answer(
                question=question,
                chunks=chunks,
                difficulty_level=difficulty_level,
                query_mode=query_mode,
                target_pages=target_pages,
            ),
            "local",
        )

    @staticmethod
    def _is_heading_line(line: str) -> bool:
        stripped = line.strip()
        if not stripped or len(stripped) > 58 or line.startswith("    "):
            return False
        if any(tok in stripped for tok in ("=", "(", ")", "{", "}", "[", "]", ";", "\"", "'", "→")):
            return False
        if stripped.endswith((".", ":", ",", "?", "!")):
            return False
        words = stripped.split()
        return 1 <= len(words) <= 6 and stripped[0].isupper()

    def _summarize_chunk_for_overview(self, chunk: RetrievedChunk, difficulty_level: str) -> str:
        lines = [ln.strip() for ln in chunk.text.splitlines() if ln.strip()]
        headings = [ln for ln in lines if self._is_heading_line(ln)]
        details = [
            ln for ln in lines
            if ln not in headings and not ln.startswith("#") and len(ln) >= 12
        ]
        # Prefer explanatory prose over raw syntax lines or short label headers ending with ":"
        prose = [
            ln for ln in details
            if " " in ln
            and not ln.endswith(":")
            and not ln.startswith('"""')
            and not re.match(
                r"^(?:print|for|while|if|elif|else|def|class|import|from|try|except|finally|with|var\d*|my_|mydict|name\s*=|str\s*=|i\s*=|item\s*=|squares\s*=|p\s*=)",
                ln,
            )
        ]
        picked_details = (prose if prose else details)[: (1 if difficulty_level == "beginner" else 2)]
        title = " · ".join(headings[:3]) if headings else f"Section from {chunk.document_title}"
        detail_text = " ".join(d[:140] for d in picked_details)
        if detail_text:
            return f"**Page {chunk.page_number} — {title}** [{chunk.index}]\n  {detail_text}"
        return f"**Page {chunk.page_number} — {title}** [{chunk.index}]"

    def _local_grounded_answer(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        difficulty_level: str,
        query_mode: str = "qa",
        target_pages: list[int] | None = None,
    ) -> str:
        """Honest extractive answer built strictly from retrieved passages (cheatsheet + prose aware)."""
        offline_footer = (
            "\n\n_Running in local offline mode (no external LLM key configured). "
            "Add `GEMINI_API_KEY` or `OPENAI_API_KEY` to `.env` for conversational AI explanations._"
        )

        # Overview / summary mode: cover every retrieved page clearly
        if query_mode == "overview":
            doc_names = list(dict.fromkeys(c.document_title for c in chunks))
            header = (
                f"Here is a topic-by-topic overview of **{', '.join(doc_names)}** "
                f"({len(chunks)} page section(s) indexed):"
            )
            sections = [self._summarize_chunk_for_overview(c, difficulty_level) for c in chunks]
            tip = "\n\nAsk about any specific page (e.g., \"explain page 3\") or concept for full details and examples."
            return f"{header}\n\n" + "\n\n".join(sections) + tip + offline_footer

        # Specific page mode: render the page cleanly with structure & examples preserved
        if query_mode == "page":
            pages_label = ", ".join(str(p) for p in sorted({c.page_number for c in chunks}))
            blocks: list[str] = []
            for c in chunks:
                max_chars = 1600 if difficulty_level == "advanced" else (900 if difficulty_level == "beginner" else 1300)
                body = c.text.strip()[:max_chars]
                blocks.append(f"**{c.document_title} — Page {c.page_number}** [{c.index}]\n{body}")
            return f"Here is the content from **Page {pages_label}**:\n\n" + "\n\n".join(blocks) + offline_footer

        # Targeted Q&A mode: handle both prose sentences AND cheatsheet headings/code lines
        q_words = _content_words(question) | {
            w.lower() for w in _WORD_RE.findall(question.lower())
            if len(w) >= 2 and w.lower() not in {"is", "in", "on", "of", "to", "do", "me", "my", "by", "an", "as", "at", "or", "be", "it", "no", "up"}
        }
        q_words -= {"explain", "expain", "explian", "tell", "give", "show", "pdf", "doc", "document", "notes", "what", "does", "how", "why", "mean"}

        scored_blocks: list[tuple[float, str, RetrievedChunk]] = []
        for chunk in chunks:
            # First score line-grouped sections (ideal for cheatsheets, bullets, code examples)
            lines = [ln for ln in chunk.text.splitlines() if ln.strip()]
            sections: list[str] = []
            current: list[str] = []
            for ln in lines:
                if current and self._is_heading_line(ln) and len("\n".join(current)) >= 40:
                    sections.append("\n".join(current))
                    current = [ln]
                else:
                    current.append(ln)
            if current:
                sections.append("\n".join(current))

            for sec in sections:
                sec_lower = sec.lower()
                sec_words = set(_WORD_RE.findall(sec_lower))
                overlap = sum(1 for w in q_words if w in sec_words or (len(w) >= 4 and w in sec_lower))
                if overlap > 0:
                    ratio = overlap / max(1, len(q_words))
                    score = overlap * 2.5 + ratio + chunk.score
                    scored_blocks.append((score, sec[:700], chunk))

            # Also add sentence-level matches for dense prose PDFs
            raw_sents = _SENTENCE_SPLIT_RE.split(chunk.text.replace("\n", " "))
            for sent in raw_sents:
                s = sent.strip()
                if len(s) < 25:
                    continue
                s_words = _content_words(s)
                overlap = len(q_words & s_words)
                if overlap > 0:
                    ratio = overlap / max(1, len(q_words))
                    score = overlap * 2.0 + ratio + chunk.score
                    scored_blocks.append((score, s, chunk))

        scored_blocks.sort(key=lambda item: item[0], reverse=True)
        picked: list[tuple[str, RetrievedChunk]] = []
        seen_text: set[str] = set()
        max_items = 2 if difficulty_level == "beginner" else (4 if difficulty_level == "advanced" else 3)

        for _, snippet, chunk in scored_blocks:
            norm = " ".join(snippet.lower().split())[:60]
            if norm in seen_text or any(norm in prev or prev in norm for prev in seen_text):
                continue
            seen_text.add(norm)
            picked.append((snippet, chunk))
            if len(picked) >= max_items:
                break

        if not picked:
            top = chunks[0]
            return (
                f"From **{top.document_title} (Page {top.page_number})** [{top.index}]:\n\n"
                f"{top.text[:900]}"
                + offline_footer
            )

        body = "\n\n".join(f"{snippet} [{chunk.index}]" for snippet, chunk in picked)
        return (
            f"Based on your uploaded study material ({difficulty_level} mode):\n\n"
            f"{body}"
            + offline_footer
        )

    def generate_quiz_raw(
        self,
        *,
        chunks: list[RetrievedChunk],
        question_count: int,
        difficulty: str,
        include_short_answer: bool,
        topic_hint: str | None = None,
        validation_feedback: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        """Generate structured quiz JSON from retrieved study chunks."""
        if self.provider != "local":
            context_block = "\n\n".join(
                f"[{c.index}] Source: {c.document_title} (Page {c.page_number})\n{c.text}"
                for c in chunks
            )
            types_rule = (
                "Mix multiple-choice ('mcq') and short-answer ('short_answer') questions."
                if include_short_answer and question_count >= 2
                else "Use only 'mcq' questions."
            )
            retry_note = f"\nPrevious output failed validation: {validation_feedback}. Fix all issues." if validation_feedback else ""
            system_prompt = (
                "You generate grounded study quizzes strictly from the provided passages. "
                "Return ONLY valid JSON matching the exact schema."
            )
            user_prompt = (
                f"Passages:\n{context_block}\n\n"
                f"Generate exactly {question_count} questions at '{difficulty}' difficulty"
                f"{f' focusing on {topic_hint}' if topic_hint else ''}. {types_rule}{retry_note}\n"
                "Required JSON schema:\n"
                "{\n"
                '  "questions": [\n'
                "    {\n"
                '      "question_type": "mcq" | "short_answer",\n'
                '      "topic": "short topic name (2-5 words)",\n'
                '      "prompt": "clear question grounded in the passage",\n'
                '      "options": ["opt A", "opt B", "opt C", "opt D"] (required for mcq, null for short_answer),\n'
                '      "answer": "exact matching option text for mcq, or reference answer for short_answer",\n'
                '      "explanation": "why this answer is correct based on the passage",\n'
                f'      "difficulty": "{difficulty}",\n'
                '      "citation_index": 1\n'
                "    }\n"
                "  ]\n"
                "}"
            )
            try:
                raw, used = self.generate_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.3,
                    json_mode=True,
                )
                return extract_json_block(raw), used
            except Exception as exc:
                logger.warning("LLM quiz generation failed (%s); using local generator.", exc)

        return self._local_generate_quiz(
            chunks=chunks,
            question_count=question_count,
            difficulty=difficulty,
            include_short_answer=include_short_answer,
            topic_hint=topic_hint,
        ), "local"

    def _local_generate_quiz(
        self,
        *,
        chunks: list[RetrievedChunk],
        question_count: int,
        difficulty: str,
        include_short_answer: bool,
        topic_hint: str | None = None,
    ) -> dict[str, Any]:
        """Deterministic grounded quiz generator built from key sentences in uploaded chunks."""
        # Collect candidate sentences & keyword pool for distractors
        candidates: list[tuple[str, RetrievedChunk, str]] = []
        vocab_counter: Counter[str] = Counter()

        for chunk in chunks:
            cleaned = chunk.text.replace("\n", " ")
            for word in _WORD_RE.findall(cleaned):
                if len(word) >= 5 and word.lower() not in _STOPWORDS and word.isalpha():
                    vocab_counter[word] += 1
            for sent in _SENTENCE_SPLIT_RE.split(cleaned):
                s = sent.strip()
                if 45 <= len(s) <= 260:
                    topic = topic_hint or _extract_topic_from_text(chunk.text, chunk.document_title.replace(".pdf", ""))
                    candidates.append((s, chunk, topic))

        if not candidates:
            # Fallback to trimmed chunk snippets
            for chunk in chunks:
                snippet = chunk.text.replace("\n", " ").strip()[:200]
                topic = topic_hint or chunk.document_title.replace(".pdf", "")[:40]
                candidates.append((snippet, chunk, topic))

        vocab_pool = [w for w, _ in vocab_counter.most_common(40)]
        questions: list[dict[str, Any]] = []

        for idx in range(question_count):
            sent, chunk, topic = candidates[idx % len(candidates)]
            make_short = include_short_answer and question_count >= 2 and (idx == question_count - 1 or (idx % 3 == 2))

            if make_short:
                questions.append(
                    {
                        "question_type": "short_answer",
                        "topic": topic[:100],
                        "prompt": (
                            f"Based on '{chunk.document_title}' (Page {chunk.page_number}), "
                            f"explain the key idea related to {topic}."
                        ),
                        "options": None,
                        "answer": sent,
                        "explanation": f"Reference passage (Page {chunk.page_number}): {sent}",
                        "difficulty": difficulty,
                        "citation_index": chunk.index,
                    }
                )
                continue

            # Pick an informative keyword inside the sentence to blank out for MCQ
            words = [w for w in _WORD_RE.findall(sent) if len(w) >= 5 and w.lower() not in _STOPWORDS and w.isalpha()]
            target_word = max(words, key=len) if words else None

            if target_word and re.search(rf"\b{re.escape(target_word)}\b", sent):
                blanked = re.sub(rf"\b{re.escape(target_word)}\b", "______", sent, count=1)
                distractors = [
                    w for w in vocab_pool if w.lower() != target_word.lower() and w.lower() not in sent.lower()
                ]
                # Ensure 3 unique distractors
                fallback_terms = ["Abstraction", "Iteration", "Latency", "Entropy", "Heuristic", "Modularity"]
                for fb in fallback_terms:
                    if len(distractors) >= 3:
                        break
                    if fb.lower() != target_word.lower() and fb not in distractors:
                        distractors.append(fb)
                options = [target_word, distractors[0], distractors[1], distractors[2]]
                # Rotate deterministically so the correct answer isn't always first
                rot = idx % 4
                options = options[rot:] + options[:rot]
                questions.append(
                    {
                        "question_type": "mcq",
                        "topic": topic[:100],
                        "prompt": f"Fill in the blank based on your study material (Page {chunk.page_number}): \"{blanked}\"",
                        "options": options,
                        "answer": target_word,
                        "explanation": f"From Page {chunk.page_number} of {chunk.document_title}: \"{sent}\"",
                        "difficulty": difficulty,
                        "citation_index": chunk.index,
                    }
                )
            else:
                questions.append(
                    {
                        "question_type": "short_answer",
                        "topic": topic[:100],
                        "prompt": f"Summarize what '{chunk.document_title}' (Page {chunk.page_number}) states about {topic}.",
                        "options": None,
                        "answer": sent,
                        "explanation": f"Reference passage (Page {chunk.page_number}): {sent}",
                        "difficulty": difficulty,
                        "citation_index": chunk.index,
                    }
                )

        return {"questions": questions}

    def evaluate_short_answer(
        self,
        *,
        prompt: str,
        reference_answer: str,
        submitted_answer: str,
    ) -> tuple[dict[str, Any], bool]:
        """Return (evaluation_dict, is_model_graded)."""
        cleaned = submitted_answer.strip()
        if not cleaned:
            return (
                {
                    "score": 0.0,
                    "what_was_correct": "No answer was submitted.",
                    "what_is_missing": "The full core explanation from the reference answer is missing.",
                    "suggested_correction": reference_answer,
                    "feedback": "Try writing at least a short explanation covering the main concept.",
                },
                False,
            )

        if self.provider != "local":
            system_prompt = (
                "You are a fair study tutor evaluating a student's short answer against a reference answer. "
                "Treat this as constructive learning feedback. Return ONLY valid JSON."
            )
            user_prompt = (
                f"Question: {prompt}\n"
                f"Reference answer: {reference_answer}\n"
                f"Student answer: {cleaned}\n\n"
                "Return JSON:\n"
                "{\n"
                '  "score": number between 0.0 and 1.0,\n'
                '  "what_was_correct": "specific parts the student got right",\n'
                '  "what_is_missing": "key missing ideas or inaccuracies",\n'
                '  "suggested_correction": "concise improved answer",\n'
                '  "feedback": "encouraging summary feedback"\n'
                "}"
            )
            try:
                raw, _ = self.generate_text(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=0.1,
                    json_mode=True,
                )
                return extract_json_block(raw), True
            except Exception as exc:
                logger.warning("Model-based short-answer grading failed (%s); using rubric overlap.", exc)

        # Transparent local rubric based on key-concept coverage
        ref_terms = _content_words(reference_answer)
        ans_terms = _content_words(cleaned)
        if not ref_terms:
            score = 0.5
            matched: list[str] = []
            missing: list[str] = []
        else:
            matched = sorted(ref_terms & ans_terms)
            missing = sorted(ref_terms - ans_terms)
            score = round(min(1.0, len(matched) / max(1, min(len(ref_terms), 8))), 2)

        what_correct = (
            f"Covered key concept(s): {', '.join(matched[:6])}."
            if matched
            else "Attempted an answer, though key reference terms were not matched."
        )
        what_missing = (
            f"Missing key concept(s): {', '.join(missing[:6])}."
            if missing
            else "All main reference concepts were mentioned."
        )
        feedback = (
            "Strong grasp of the concept! (Local rubric score — treat as formative feedback.)"
            if score >= 0.75
            else "Partially correct — review the missing concepts and compare with the reference answer."
            if score >= 0.4
            else "Needs review — revisit the cited page and compare key ideas below."
        )
        return (
            {
                "score": score,
                "what_was_correct": what_correct,
                "what_is_missing": what_missing,
                "suggested_correction": reference_answer,
                "feedback": feedback,
            },
            True,
        )

    def _call_gemini(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        key = self.settings.gemini_api_key.strip()
        model = self.settings.gemini_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={key}"
        )
        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": generation_config,
        }
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(p.get("text", "") for p in parts).strip()

    def _call_openai(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_mode: bool,
    ) -> str:
        key = self.settings.openai_api_key.strip()
        model = self.settings.openai_model
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        with httpx.Client(timeout=45.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
