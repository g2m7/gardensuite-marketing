import puppeteer from 'puppeteer-core';
import { resolve } from 'path';

const html = resolve('collateral/visiting-card/index.html');
const outPdf = resolve('deliverables/visiting-card/GardenSuite_Visiting_Card.pdf');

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
  width: '95mm',
  height: '57mm',
  printBackground: true,
  margin: { top: 0, right: 0, bottom: 0, left: 0 },
  preferCSSPageSize: true,
});

await browser.close();
console.log('Visiting Card PDF saved to', outPdf);
