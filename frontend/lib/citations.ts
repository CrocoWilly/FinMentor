// How a retrieved passage is shown to the user. PDFs cite a page or page range, Markdown
// cites a section (design doc 7.3). A chunk may merge adjacent pages, so the single-page
// and range cases are both real.
import type { Citation } from "@/lib/schemas";

export function citationLabel(source: Citation): string {
  const title = `《${source.document_title}》`;
  if (source.source_type === "markdown") {
    return source.section_title ? `${title} ${source.section_title}` : title;
  }
  if (source.page_start === null) return title;
  if (source.page_end === null || source.page_end === source.page_start) {
    return `${title} 第 ${source.page_start} 頁`;
  }
  return `${title} 第 ${source.page_start}–${source.page_end} 頁`;
}
