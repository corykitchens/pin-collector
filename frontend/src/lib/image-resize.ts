/**
 * Resize photos in the browser before upload (requirements 9: ~2560 px long edge).
 * createImageBitmap applies the EXIF rotation, and re-encoding through a canvas drops
 * all metadata, including GPS location.
 */

export const MAX_EDGE = 2560;
export const JPEG_QUALITY = 0.85;

export function fitWithin(width: number, height: number, maxEdge = MAX_EDGE): { width: number; height: number } {
  const longest = Math.max(width, height);
  if (longest <= maxEdge) return { width, height };
  const scale = maxEdge / longest;
  return { width: Math.round(width * scale), height: Math.round(height * scale) };
}

export function outputType(inputType: string): "image/png" | "image/jpeg" {
  return inputType === "image/png" ? "image/png" : "image/jpeg";
}

export function outputName(name: string, type: string): string {
  const base = name.replace(/\.[^.]+$/, "") || "photo";
  return `${base}.${type === "image/png" ? "png" : "jpg"}`;
}

export async function resizeImage(file: File, maxEdge = MAX_EDGE): Promise<File> {
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    // e.g. HEIC on browsers that can't decode it: send as-is and let the server decide.
    return file;
  }
  const { width, height } = fitWithin(bitmap.width, bitmap.height, maxEdge);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    bitmap.close();
    return file;
  }
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();

  const type = outputType(file.type);
  const blob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, type, type === "image/jpeg" ? JPEG_QUALITY : undefined),
  );
  if (!blob) return file;
  return new File([blob], outputName(file.name, type), { type, lastModified: Date.now() });
}
