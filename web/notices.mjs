import { copyFileSync } from "node:fs";

for (const font of ["manrope", "dm-sans"]) {
  copyFileSync(
    `node_modules/@fontsource-variable/${font}/LICENSE`,
    `../src/career_agent/static/${font}-LICENSE.txt`,
  );
}
