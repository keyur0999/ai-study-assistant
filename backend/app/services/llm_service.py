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
    ) -> tuple[str, str]:
        """Generate a grounded RAG answer citing [n] indices from retrieved chunks."""
        context_block = "\n\n".join(
            f"[{c.index}] Source: {c.document_title} (Page {c.page_number})\n{c.text}"
            for c in chunks
        )
        system_prompt = (
            "You are an accurate AI Study Assistant tutor. Answer the student's question "
            "using ONLY the provided context passages. "
            "Rules:\n"
            "1. Cite supporting passages inline using bracket numbers like [1] or [2].\n"
            "2. Never invent facts, page numbers, or citations that are not in the context.\n"
            "3. If the context does not contain enough information to answer the question, "
            "state clearly that the uploaded material does not contain enough information.\n"
            f"4. Adapt explanation depth for a {difficulty_level} learner."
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

        return self._local_grounded_answer(question=question, chunks=chunks, difficulty_level=difficulty_level), "local"

    def _local_grounded_answer(
        self,
        *,
        question: str,
        chunks: list[RetrievedChunk],
        difficulty_level: str,
    ) -> str:
        """Honest extractive answer built strictly from retrieved passages (no hallucination)."""
        q_words = _content_words(question)
        scored_sentences: list[tuple[float, str, RetrievedChunk]] = []

        for chunk in chunks:
            raw_sents = _SENTENCE_SPLIT_RE.split(chunk.text.replace("\n", " "))
            for sent in raw_sents:
                s = sent.strip()
                if len(s) < 25:
                    continue
                s_words = _content_words(s)
                overlap = len(q_words & s_words)
                ratio = (overlap / len(q_words)) if q_words else 0.0
                score = overlap * 2.0 + ratio + chunk.score
                scored_sentences.append((score, s, chunk))

        scored_sentences.sort(key=lambda item: item[0], reverse=True)
        picked: list[tuple[str, RetrievedChunk]] = []
        seen_text: set[str] = set()
        max_sents = 3 if difficulty_level == "beginner" else (5 if difficulty_level == "advanced" else 4)

        for _, sent, chunk in scored_sentences:
            norm = sent.lower()[:80]
            if norm in seen_text:
                continue
            seen_text.add(norm)
            picked.append((sent, chunk))
            if len(picked) >= max_sents:
                break

        if not picked:
            top = chunks[0]
            return (
                f"Based on your uploaded material, here is the closest relevant excerpt:\n\n"
                f"{top.text[:500]} [{top.index}]\n\n"
                f"_Note: Generated in local offline mode (extractive summary). Add a Gemini or OpenAI API key in `.env` for synthesized explanations._"
            )

        bullets = "\n".join(f"- {sent} [{chunk.index}]" for sent, chunk in picked)
        return (
            f"Based on your uploaded study material ({difficulty_level} mode):\n\n"
            f"{bullets}\n\n"
            f"_Note: Generated in local offline mode from retrieved passages. "
            f"Add `GEMINI_API_KEY` or `OPENAI_API_KEY` in `.env` for richer conversational tutoring._"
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
