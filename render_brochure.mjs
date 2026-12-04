import puppeteer from 'puppeteer-core';
import { resolve } from 'path';

const html = resolve('collateral/brochures/4-page-brochure/index.html');
const outPdf = resolve('deliverables/brochures/GardenSuite_4Page_Brochure_2026.pdf');

const browser = await puppeteer.launch({
  headless: true,
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args: ['--no-sandbox', '--disable-gpu']
});

const page = await browser.newPage();
await page.goto('file://' + html, { waitUntil: 'networkidle0', timeout: 30000 });
await page.evaluate(() => document.fonts.ready);
await new Promise(r => setTimeout(r, 2000));

await page.pdf({
  path: outPdf,
  format: 'A4',
  printBackground: true,
  margin: { top: 0, right: 0, bottom: 0, left: 0 },
  preferCSSPageSize: true,
});

await browser.close();
console.log('PDF saved to', outPdf);
