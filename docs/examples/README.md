# Regenerate the examples

Run from the repository root with the dependencies in the [skill setup guide](../../skills/research-visualization/README.md). Write to a temporary directory first.

```sh
example_out=$(mktemp -d)
skill=skills/research-visualization
python3 "$skill/scripts/render.py" docs/examples/timeline.json "$example_out"
python3 "$skill/scripts/explore.py" docs/examples/reading-paths.json "$example_out"
mv "$example_out/network.svg" "$example_out/reading-paths.svg"
```

To regenerate the matrix PNG, install Playwright and Google Chrome, then capture the SVG at twice its display size. Run from a directory where Node.js can import Playwright.

```sh
node - "$example_out" <<'JS'
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

(async () => {
  const dir = resolve(process.argv[2]);
  const browser = await chromium.launch({ channel: "chrome", chromiumSandbox: true });
  try {
    const page = await browser.newPage({ viewport: { width: 900, height: 800 }, deviceScaleFactor: 2 });
    await page.goto(pathToFileURL(resolve(dir, "reading-paths.svg")).href);
    await page.locator("svg").screenshot({ path: resolve(dir, "reading-paths.png") });
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
JS
```

Open `timeline.svg` and `index.html`. The timeline links to papers. Keep the explorer and relation SVG in the same directory so the matrix links resolve. The two example inputs contain select public paper and citation records.
