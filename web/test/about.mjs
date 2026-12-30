// looks at our about page in four windows, all pictures and links must lead somewhere and nothing may stick out, then at each header on a phone
import { end, fault, home, launch, measure, open, shoot } from "./site.mjs";

async function look() {
  const { images } = document;
  for (const one of images) one.loading = "eager";
  await Promise.all(Array.from(images, (one) => one.decode().catch(() => {})));
  const own = [...new Set(Array.from([...document.links, ...document.querySelectorAll("link[rel$=icon]")], ({ href }) => href))].filter((href) => href.startsWith(location.origin));
  const lost = await Promise.all(own.map(async (href) => ((await fetch(href)).ok ? [] : [`link ${href}`])));
  return [
    ...Array.from(images).filter((one) => !one.naturalWidth).map((one) => `picture ${one.src}`), ...lost.flat(),
    ...document.querySelector("h1 + p").getBoundingClientRect().bottom > innerHeight ? ["room for its first words"] : [],
  ];
}

// all links of a header on one line, with room between
const line = async () => {
  await document.fonts.ready;
  const [logo, ...links] = Array.from(document.querySelectorAll("header > a, header > nav > *"), (one) => one.getBoundingClientRect());
  return links[0].left > logo.right + 8 && links.at(-1).right <= innerWidth && links.every(({ top }) => top === logo.top);
};
const check = async (page, name) => (await page.evaluate(line)) || fault(`${name} has no one line for its header`);

const browser = await launch();
await Promise.all([[1440, 900], [768, 1024], [360, 640], [320, 640]].map(async ([width, height]) => {
  const page = await open(browser, width, height), name = `about-${width}`;
  await page.goto(`${home}about/`);
  await measure(page, name);
  await check(page, name);
  for (const what of await page.evaluate(look)) fault(`${name} has no ${what}`);
  await shoot(page, name);
}));
const page = await browser.newPage({ viewport: { width: 360, height: 640 }, isMobile: true, javaScriptEnabled: false });
for (const path of ["", "lab.html", "chip/"]) {
  await page.goto(home + path);
  await check(page, `/${path}`);
}
await browser.close();
end("about page works");
