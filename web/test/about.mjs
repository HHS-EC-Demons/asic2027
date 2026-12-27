// looks at our about page in four windows, all pictures and links must lead somewhere and nothing may stick out
import { end, fault, home, launch, measure, open, shoot } from "./site.mjs";

async function look() {
  const box = (el) => el.getBoundingClientRect(), [logo, ...links] = Array.from(document.querySelectorAll("header a"), box), { images } = document;
  for (const one of images) one.loading = "eager";
  await Promise.all(Array.from(images, (one) => one.decode().catch(() => {})));
  const own = [...new Set(Array.from(document.links, ({ href }) => href))].filter((href) => href.startsWith(location.origin));
  const lost = await Promise.all(own.map(async (href) => ((await fetch(href)).ok ? [] : [`link ${href}`])));
  return [
    ...Array.from(images).filter((one) => !one.naturalWidth).map((one) => `picture ${one.src}`), ...lost.flat(),
    ...links.some(({ top, right }) => top !== logo.top || right > innerWidth) || links[0].left < logo.right + 4 ? ["one line for its header"] : [],
    ...box(document.querySelector("h1 + p")).bottom > innerHeight ? ["room for its first words"] : [],
  ];
}

const browser = await launch();
await Promise.all([[1440, 900], [768, 1024], [360, 640], [320, 640]].map(async ([width, height]) => {
  const page = await open(browser, width, height), name = `about-${width}`;
  await page.goto(`${home}about/`);
  await measure(page, name);
  for (const what of await page.evaluate(look)) fault(`${name} has no ${what}`);
  await shoot(page, name);
}));
await browser.close();
end("about page works");
