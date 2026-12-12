import html2canvas from 'html2canvas';

export async function captureFrame(iframe: HTMLIFrameElement | null): Promise<Blob> {
  const doc = iframe?.contentDocument;
  const win = iframe?.contentWindow;
  if (!iframe || !doc || !doc.body || !win) {
    throw new Error('The preview frame is not ready yet. Wait for the app to load, then try again.');
  }
  const width = Math.max(doc.documentElement.scrollWidth, doc.body.scrollWidth, iframe.clientWidth);
  const height = Math.max(doc.documentElement.scrollHeight, doc.body.scrollHeight, iframe.clientHeight);
  const canvas = await html2canvas(doc.body, {
    backgroundColor: win.getComputedStyle(doc.body).backgroundColor || '#ffffff',
    width,
    height,
    windowWidth: Math.max(width, iframe.clientWidth),
    windowHeight: Math.max(height, iframe.clientHeight),
    scale: Math.min(3, Math.max(2, 1080 / Math.max(width, 1))),
    useCORS: true,
    logging: false,
  });
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error('The browser could not encode the screenshot.'));
    }, 'image/png');
  });
}
