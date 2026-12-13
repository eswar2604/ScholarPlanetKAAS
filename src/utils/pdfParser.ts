import * as pdfjsLib from 'pdfjs-dist';

// Configure PDF.js worker for Vite bundler
pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
  'pdfjs-dist/build/pdf.worker.min.mjs',
  import.meta.url
).toString();

export async function extractTextFromFile(file: File): Promise<{
  text: string;
  wordCount: number;
  pageCount?: number;
}> {
  const isPdf =
    file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');

  if (!isPdf) {
    const raw = await file.text();
    const cleaned = raw.replace(/\r\n/g, '\n').trim();
    return {
      text: cleaned.slice(0, 24000),
      wordCount: cleaned.split(/\s+/).filter(Boolean).length,
    };
  }

  const buffer = await file.arrayBuffer();
  const loadingTask = pdfjsLib.getDocument({ data: buffer });
  const pdf = await loadingTask.promise;

  const pageTexts: string[] = [];
  for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
    const page = await pdf.getPage(pageNum);
    const content = await page.getTextContent();
    const strings = content.items
      .map((item) => ('str' in item ? item.str : ''))
      .filter(Boolean);
    const pageStr = strings.join(' ').replace(/\s+/g, ' ').trim();
    if (pageStr) {
      pageTexts.push(`[Page ${pageNum}] ${pageStr}`);
    }
  }

  const fullText = pageTexts.join('\n\n').trim();
  const finalText =
    fullText ||
    'No selectable text found in this PDF (it may be a scanned image PDF). Try pasting text or uploading a text-based PDF.';

  return {
    text: finalText.slice(0, 32000),
    wordCount: finalText.split(/\s+/).filter(Boolean).length,
    pageCount: pdf.numPages,
  };
}
