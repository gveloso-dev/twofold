// App icons from one SVG (money/static/logo.svg): node tools/icons.js. Renders PNGs with headless Chromium.
const { chromium } = require(process.env.HOME + '/.local/pwtool/node_modules/playwright-core');
const fs = require('fs'), dir = __dirname + '/../money/static/';
const svg = fs.readFileSync(dir + 'logo.svg', 'utf8');
// Full-bleed square (iOS rounds it; maskable keeps the mark inside the 80% safe circle)
const bleed = (scale) => svg.replace('rx="114"', 'rx="0"').replace('<g fill="#fff">', `<g fill="#fff" transform="translate(256 256) scale(${scale}) translate(-256 -256)">`);
const OUT = [['icon-180.png', 180, bleed(1)], ['icon-192.png', 192, svg], ['icon-512.png', 512, svg], ['icon-maskable-512.png', 512, bleed(0.8)]];
(async () => {
  const b = await chromium.launch({ executablePath: process.env.HOME + '/Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell' });
  for (const [name, size, s] of OUT) {
    const p = await b.newPage({ viewport: { width: size, height: size } });
    await p.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block;width:${size}px;height:${size}px}</style>${s}`);
    await p.screenshot({ path: dir + name, omitBackground: true });
    await p.close();
  }
  await b.close();
  console.log('icons written');
})();
