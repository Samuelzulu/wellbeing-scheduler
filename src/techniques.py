"""Evidence-based study-technique knowledge base.

This module is the substitute for "training the model on study techniques".
Fine-tuning an LLM on learning science would be expensive, opaque and would go
stale the moment the prompt changed. Instead the techniques live here as
structured, reviewable data, and the study assistant injects the relevant ones
into every prompt — a small, deterministic form of retrieval-augmented
generation. Adding a technique is a data change, not a training run.

Evidence labels follow the vocabulary of Dunlosky et al. (2013),
"Improving Students' Learning With Effective Learning Techniques":

    "strong"        replicated experimental support
    "moderate"      good support, but narrower conditions or fewer replications
    "practitioner"  a method built from supported principles, less direct evidence
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Sequence

# techniques every generated artefact must build on
FUNDAMENTAL_IDS = ("retrieval_practice", "spaced_repetition")


@dataclass(frozen=True)
class StudyTechnique:
    id: str
    name: str
    evidence: str
    citation: str
    summary: str
    steps: tuple
    tags: tuple
    directive: str


TECHNIQUES: tuple = (
    StudyTechnique(
        id="retrieval_practice",
        name="Retrieval practice (active recall)",
        evidence="strong",
        citation="Roediger & Karpicke, 2006",
        summary=(
            "Pulling information out of memory strengthens it far more than putting it back in. "
            "Testing yourself is study, not assessment."
        ),
        steps=(
            "close the notes and write everything you remember",
            "check only afterwards, in a different colour",
            "mark the gaps and make a question for each one",
            "answer those questions again tomorrow",
        ),
        tags=("memory", "exam", "recall", "memorise", "revise", "quiz", "test"),
        directive=(
            "Never restate source material as prose. Convert it into questions the student must "
            "answer from memory, and keep the answers where they can check them afterwards."
        ),
    ),
    StudyTechnique(
        id="spaced_repetition",
        name="Spaced repetition",
        evidence="strong",
        citation="Cepeda et al., 2006",
        summary=(
            "The same total study time produces far more durable memory when the sessions are "
            "spread out and each review happens just as the last one is fading."
        ),
        steps=(
            "review within a day of learning",
            "then again at roughly 3, 7, 16 and 35 days",
            "review before you feel ready, not after",
            "short sessions beat one long session",
        ),
        tags=("memory", "exam", "long-term", "revision", "plan", "week", "schedule"),
        directive=(
            "Give every fact, card or question a review date. Spread the hardest material across "
            "several sessions instead of one block, and say explicitly when to come back to it."
        ),
    ),
    StudyTechnique(
        id="interleaving",
        name="Interleaving",
        evidence="moderate",
        citation="Rohrer & Taylor, 2007",
        summary=(
            "Mixing different problem types in one session feels harder and worse, but produces "
            "better transfer than grinding one type at a time."
        ),
        steps=(
            "shuffle problem types instead of blocking them",
            "ask 'which method applies here?' before solving",
            "accept that accuracy will dip during practice",
        ),
        tags=("problem-solving", "math", "maths", "practice", "coding", "physics", "chemistry", "problem"),
        directive=(
            "Interleave the practice items: alternate problem types and make the student choose "
            "the method each time rather than applying the same formula repeatedly."
        ),
    ),
    StudyTechnique(
        id="worked_example_fading",
        name="Worked examples with fading guidance",
        evidence="strong",
        citation="Sweller, 1988",
        summary=(
            "For new material a fully worked solution teaches more than solving from scratch, "
            "because it frees working memory to notice the structure. Support is then removed step "
            "by step."
        ),
        steps=(
            "study one complete worked example line by line",
            "redo it with the last steps blanked out",
            "attempt a new problem with only a hint sheet",
            "finish with a cold, unsupported problem",
        ),
        tags=("problem-solving", "math", "maths", "coding", "new", "beginner", "calculation", "derivation"),
        directive=(
            "Include at least one fully worked example, then one with steps deliberately blanked, "
            "then an unsupported problem of the same shape."
        ),
    ),
    StudyTechnique(
        id="elaborative_interrogation",
        name="Elaborative interrogation",
        evidence="moderate",
        citation="Dunlosky et al., 2013",
        summary=(
            "Asking and answering 'why is this true?' and 'why does this happen rather than "
            "something else?' links new facts to what you already know, which is what makes them "
            "findable later."
        ),
        steps=(
            "for each fact, write a 'why?' question",
            "answer it in your own words without looking",
            "compare with the source and fix the mislink",
        ),
        tags=("concept", "reading", "why", "understanding", "theory", "history", "psychology"),
        directive=(
            "For each key fact, attach a 'why does this happen?' question with a one-sentence "
            "explanation, and connect it to something the student already knows."
        ),
    ),
    StudyTechnique(
        id="self_explanation",
        name="Self-explanation",
        evidence="moderate",
        citation="Chi et al., 1989",
        summary=(
            "Students who explain each step of a solution to themselves learn more than students "
            "who only read it, even when the reading time is identical."
        ),
        steps=(
            "after each step, say what it achieved and why it was legal",
            "name the principle being used",
            "write the explanation in the margin",
        ),
        tags=("concept", "reading", "understanding", "proof", "code", "algorithm"),
        directive=(
            "Annotate reasoning step by step: what each step does, and which principle or rule "
            "makes it valid."
        ),
    ),
    StudyTechnique(
        id="feynman_technique",
        name="Feynman technique (explain it simply)",
        evidence="practitioner",
        citation="builds on self-explanation and the generation effect",
        summary=(
            "Explaining a concept in plain language to someone who does not know it exposes the "
            "exact places where your understanding is borrowed words rather than understanding."
        ),
        steps=(
            "write the idea as if teaching a younger student",
            "ban jargon; define every term you use",
            "find the sentence where you get vague, and go back to the source",
            "rewrite it shorter",
        ),
        tags=("concept", "explain", "beginner", "understanding", "definition", "teach"),
        directive=(
            "Explain plainly and briefly, define each technical term the first time it appears, "
            "and add a short 'teach it back' script the student could say out loud."
        ),
    ),
    StudyTechnique(
        id="dual_coding",
        name="Dual coding",
        evidence="moderate",
        citation="Paivio, dual-coding theory",
        summary=(
            "Pairing words with a picture, timeline or diagram gives the same idea two routes back "
            "into memory, provided the picture carries meaning rather than decoration."
        ),
        steps=(
            "draw the process as boxes and arrows",
            "label every arrow with what it does",
            "reproduce the diagram from memory",
        ),
        tags=("diagram", "visual", "process", "anatomy", "biology", "cycle", "chart", "map"),
        directive=(
            "Describe one diagram worth drawing: the boxes, the arrows and what each arrow means, "
            "in text the student could sketch. No decorative visuals."
        ),
    ),
    StudyTechnique(
        id="concrete_examples",
        name="Concrete examples",
        evidence="moderate",
        citation="Dunlosky et al., 2013",
        summary=(
            "Abstract rules become usable when they are attached to a specific case, and one "
            "contrasting case that breaks the rule sharpens the boundary."
        ),
        steps=(
            "take one worked, specific case",
            "take one near-miss that does not fit the rule",
            "say what distinguishes them",
        ),
        tags=("concept", "example", "abstract", "theory", "definition", "statistics"),
        directive=(
            "Give one concrete worked case and one contrasting case that looks similar but does "
            "not fit, then state what separates them."
        ),
    ),
    StudyTechnique(
        id="pretesting",
        name="Pretesting (guess before you learn)",
        evidence="moderate",
        citation="Kornell, Hays & Bjork, 2009",
        summary=(
            "Attempting questions before studying, even when the guesses are wrong, improves later "
            "retention and instantly shows what you already know."
        ),
        steps=(
            "answer three questions cold, before reading",
            "mark confidence next to each guess",
            "study only what you got wrong or guessed",
        ),
        tags=("exam", "new", "diagnostic", "start", "pretest"),
        directive=(
            "Open with a short cold diagnostic: a few questions to attempt before any explanation, "
            "with answers held back."
        ),
    ),
    StudyTechnique(
        id="bloom_ladder",
        name="Bloom's taxonomy ladder",
        evidence="practitioner",
        citation="Bloom; Anderson & Krathwohl, 2001",
        summary=(
            "Questions that only ask you to remember produce remembering. Moving up the ladder "
            "(remember, understand, apply, analyse, evaluate, create) is what exam marks are "
            "usually awarded for."
        ),
        steps=(
            "start with remember and understand questions",
            "add apply and analyse questions",
            "finish with evaluate or create prompts",
        ),
        tags=("questions", "exam", "difficulty", "depth", "essay", "discussion"),
        directive=(
            "Label every question with its Bloom level and include the higher levels; do not write "
            "a set that is all recall."
        ),
    ),
    StudyTechnique(
        id="sq3r",
        name="SQ3R reading method",
        evidence="practitioner",
        citation="Robinson, 1946",
        summary=(
            "Survey, question, read, recite, review: a structure that turns passive reading of a "
            "chapter into a sequence of questions the chapter has to answer."
        ),
        steps=(
            "survey headings, figures and summary first",
            "turn every heading into a question",
            "read to answer only that question",
            "recite the answer with the book shut",
            "review the questions at the end of the week",
        ),
        tags=("reading", "textbook", "chapter", "notes", "assigned", "article"),
        directive=(
            "Structure the notes as questions derived from headings, with answers the student must "
            "produce before checking the source."
        ),
    ),
    StudyTechnique(
        id="sleep_consolidation",
        name="Sleep and consolidation",
        evidence="moderate",
        citation="Rasch & Born, 2013",
        summary=(
            "Memory is stabilised during sleep, so a review right before bed and a full night beat "
            "the same review at 2am. Cramming trades tomorrow's recall for tonight's."
        ),
        steps=(
            "finish the hardest review in the early evening",
            "do a two-minute recall pass just before sleep",
            "never schedule new learning after your cutoff",
        ),
        tags=("memory", "exam", "schedule", "wellbeing", "revision", "night", "cram"),
        directive=(
            "Keep new learning out of late-night slots, and place the final recall pass earlier in "
            "the evening. Recommend a short pre-sleep review instead of a late cram."
        ),
    ),
)

TECHNIQUE_BY_ID: Dict[str, StudyTechnique] = {t.id: t for t in TECHNIQUES}

# practices with weak evidence — generated material must not fall back on these
LOW_UTILITY_EVIDENCE: tuple = (
    ("re-reading the source", "feels fluent, but fluency is not recall (Dunlosky et al., 2013)"),
    ("highlighting or underlining", "marks text without making it retrievable"),
    ("copying notes verbatim", "moves words without processing them"),
    ("cramming the night before", "raises tonight's performance and lowers retention"),
    ("summarising into flowing prose", "only useful when followed by self-testing"),
)

_WORD = re.compile(r"[a-z0-9]+")


def _tokenise(text: str) -> set:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2}


def select_techniques(context: str = "", limit: int = 4) -> List[StudyTechnique]:
    """Pick the techniques that fit a study context (topic, course, task type).

    Retrieval practice and spaced repetition always lead, because they are the
    two techniques with the strongest evidence and every artefact should use
    them. The remaining slots go to the techniques whose tags best match the
    context words. Ties break on the order techniques are declared, so the
    result is deterministic and testable.
    """
    tokens = _tokenise(context or "")
    scored = []
    for order, technique in enumerate(TECHNIQUES):
        matches = sum(1 for tag in technique.tags if tag in tokens)
        matches += sum(1 for word in _tokenise(technique.name) if word in tokens)
        scored.append((-matches, order, technique))
    scored.sort(key=lambda item: (item[0], item[1]))

    chosen: List[StudyTechnique] = []
    for _, _, technique in scored:
        if len(chosen) + len(FUNDAMENTAL_IDS) >= limit:
            break
        if technique.id in FUNDAMENTAL_IDS:
            continue
        chosen.append(technique)

    lead = [TECHNIQUE_BY_ID[tid] for tid in FUNDAMENTAL_IDS]
    return (lead + chosen)[:limit]


def render_techniques(techniques: Sequence[StudyTechnique]) -> str:
    """Render the selected techniques as a prompt block."""
    blocks = []
    for t in techniques:
        blocks.append(
            f"### {t.name} [id: {t.id}] (evidence: {t.evidence}; {t.citation})\n"
            f"{t.summary}\n"
            f"How to apply it: {'; '.join(t.steps)}.\n"
            f"Required in your output: {t.directive}"
        )
    return "\n\n".join(blocks)


def render_anti_patterns() -> str:
    """Render the practices the model must avoid."""
    lines = ["Do NOT produce any of the following, even if it is simpler:"]
    for practice, reason in LOW_UTILITY_EVIDENCE:
        lines.append(f"- {practice} — {reason}")
    return "\n".join(lines)
