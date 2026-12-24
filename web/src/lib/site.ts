import type { PrintKind } from "./print";

export const MAKER = { name: "Melove Gupta", url: "https://github.com/MeloveGupta" };

export const REPOSITORY = "https://github.com/MeloveGupta/legal-rag";

/** Questions that the API's invented sample data has prepared answers for. */
export const SAMPLE_QUESTIONS = {
  answered: "What happens if I return a library book late?",
  notCovered: "What is the penalty for stealing a library book?",
  limitReached: "How long can I keep a library book?",
};

type Situation = {
  title: string;
  question: string;
  field: string;
  print: { seed: number; kind: PrintKind; gap: number };
};

/** Ways in for someone who knows what happened but not what the law calls it. */
export const SITUATIONS: Situation[] = [
  {
    title: "Someone cheated me online",
    question: "What is the punishment for cheating someone out of money online?",
    field: "field-vermilion",
    print: { seed: 31, kind: "double", gap: 8.5 },
  },
  {
    title: "I was forced to sign a contract",
    question: "Can I cancel a contract if my consent was caused by coercion?",
    field: "field-yellow",
    print: { seed: 12, kind: "loop-right", gap: 10 },
  },
  {
    title: "A government office won’t reply",
    question: "How long does a government office have to answer an RTI request?",
    field: "field-blue",
    print: { seed: 21, kind: "whorl", gap: 9 },
  },
  {
    title: "My employer hasn’t paid me",
    question: "What is the time limit for payment of wages by an employer?",
    field: "field-green",
    print: { seed: 5, kind: "arch", gap: 9 },
  },
  {
    title: "I was sold something faulty",
    question: "What can a consumer get if a product they bought is defective?",
    field: "field-sky",
    print: { seed: 44, kind: "whorl", gap: 11 },
  },
  {
    title: "We both want a divorce",
    question: "How does a Hindu couple get a divorce by mutual consent?",
    field: "field-pink",
    print: { seed: 9, kind: "loop-left", gap: 9 },
  },
];

/** Suggestions for the "Which law?" box. Any other Act's name can be typed in. */
export const WELL_KNOWN_ACTS = [
  "Bharatiya Nyaya Sanhita",
  "Bharatiya Nagarik Suraksha Sanhita",
  "Constitution of India",
  "Consumer Protection Act",
  "Hindu Marriage Act",
  "Indian Contract Act",
  "Information Technology Act",
  "Right to Information Act",
];
