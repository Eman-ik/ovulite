/**
 * Save a file the server sent as JSON ({filename, media_type, content_base64}). Files are asked for as JSON, not as
 * the file itself: a download manager (Internet Download Manager on the demo laptop) takes a PDF answer away from the
 * page and leaves it a "Network Error"; JSON reaches the page, and the page saves the file (DEC-107 step 8).
 */
export interface Base64File {
  filename: string;
  media_type: string;
  content_base64: string;
}

export function saveBase64File(data: Base64File): string {
  const bytes = Uint8Array.from(atob(data.content_base64), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: data.media_type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = data.filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // Released later, not at once: the browser reads the file after the click, and a PDF released at once was saved
  // as an empty "downloads.htm" in Chrome.
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  return data.filename;
}
