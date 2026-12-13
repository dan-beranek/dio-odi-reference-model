import sharp from "sharp";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

const root = process.cwd();
const familyDir = path.join(root, "assets", "brand", "family");
const sourceBase = "https://raw.githubusercontent.com/dan-beranek/dio-odi-autorsky-koncept/main/assets/brand/family";
const names = ["dio-odi", "apps", "mcp", "planner"];
const sizes = [512, 1024];

await mkdir(familyDir, { recursive: true });

for (const name of names) {
  const response = await fetch(`${sourceBase}/${name}.svg`);
  if (!response.ok) throw new Error(`Could not fetch ${name}.svg: HTTP ${response.status}`);
  const svgText = await response.text();
  if (!svgText.includes("<svg")) throw new Error(`Invalid SVG source for ${name}`);
  const svgPath = path.join(familyDir, `${name}.svg`);
  await writeFile(svgPath, svgText, "utf8");
  const svg = await readFile(svgPath);

  for (const size of sizes) {
    const dir = path.join(familyDir, "raster", String(size));
    await mkdir(dir, { recursive: true });
    const output = path.join(dir, `${name}-${size}.png`);
    await sharp(svg, { density: 1024, failOn: "error" })
      .resize(size, size, {
        fit: "contain",
        position: "centre",
        kernel: "lanczos3",
        background: { r: 0, g: 0, b: 0, alpha: 0 },
      })
      .png({ compressionLevel: 9, palette: false })
      .toFile(output);
    const meta = await sharp(output).metadata();
    if (meta.format !== "png" || meta.width !== size || meta.height !== size || !meta.hasAlpha) {
      throw new Error(`Invalid export: ${output}`);
    }
    process.stdout.write(`Synced ${output} (${meta.width}x${meta.height}, alpha)\n`);
  }
}
