// Zod schemas mirroring the backend's Pydantic Literal contracts (app/schemas/*.py).
// Client-side validation is for UX — the backend re-validates and is the real defence.
// Keeping the enums here in one place means the onboarding form and the API types agree.
import { z } from "zod";

export const experienceLevels = [
  "beginner",
  "basic_knowledge",
  "completed_finance_course",
] as const;

export const learningGoals = [
  "personal_finance",
  "investment_basics",
  "financial_products",
  "financial_news",
] as const;

export const preferredStyles = [
  "real_life_examples",
  "concise_bullets",
  "mathematical_explanation",
] as const;

export const profileSchema = z.object({
  experience_level: z.enum(experienceLevels),
  learning_goal: z.enum(learningGoals),
  preferred_style: z.enum(preferredStyles),
});

export type ProfileInput = z.infer<typeof profileSchema>;

export interface ProfileResponse extends ProfileInput {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  title_source: string;
  model_provider: string | null;
  model_name: string | null;
  created_at: string;
  updated_at: string;
}

/** Generation metrics, mirroring the SSE metadata event and the columns on `messages`. */
/** Why an answer has no citations. "no_match" means the search ran and the course
 *  material does not cover the question — worth telling the student. "unavailable"
 *  means we never searched (embedding outage, retrieval disabled), which is not a
 *  claim about the material and must not be shown as one. */
export type RetrievalStatus = "grounded" | "no_match" | "unavailable";

export interface ChatMetadata {
  provider: string;
  model: string | null;
  time_to_first_token_ms: number;
  total_latency_ms: number;
  tokens_generated: number;
  tokens_per_second: number;
}

/** One retrieved passage, as emitted by the SSE `citation` event and stored on the
 *  message. A chunk may span pages, so page_start and page_end can differ. Markdown
 *  sources have no page numbers and carry a section_title instead. */
export interface Citation {
  chunk_id: string;
  document_id: string;
  document_title: string;
  source_type: "pdf" | "markdown";
  chunk_type: "text" | "table";
  page_start: number | null;
  page_end: number | null;
  section_title: string | null;
  preview: string;
  similarity: number;
}

export interface MessageDTO {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  status: string;
  tokens_per_second: number | null;
  time_to_first_token_ms: number | null;
  model_provider: string | null;
  retrieval_sources: Citation[] | null;
  created_at: string;
}
