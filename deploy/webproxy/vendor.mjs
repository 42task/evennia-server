// Copy only client assets and their license notices into the runtime image.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename } from "node:path";

mkdirSync("vendor", { recursive: true });
const assets = {
    "bootstrap": ["LICENSE", "dist/css/bootstrap.min.css"],
    "jquery": ["LICENSE.txt", "dist/jquery.min.js"],
    "favico.js": ["MIT-LICENSE.txt", "favico-0.3.10.min.js"],
    "golden-layout": [
        "LICENSE", "dist/goldenlayout.min.js",
        "src/css/goldenlayout-base.css", "src/css/goldenlayout-dark-theme.css",
    ],
};
const notices = [];
for (const [name, [license, ...files]] of Object.entries(assets)) {
    const dir = "node_modules/" + name + "/";
    notices.push(name + "\n" + readFileSync(dir + license, "utf8"));
    for (const file of files) copyFileSync(dir + file, "vendor/" + basename(file));
}
writeFileSync("vendor/LICENSES.txt", notices.join("\n\n"));
