import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

const phone = (width: number, height: number) => ({ viewport: { width, height }, isMobile: true, hasTouch: true });
const SCREENS = {
  "small phone": phone(320, 568),
  phone: phone(375, 667),
  "phone sideways": phone(750, 340),
  tablet: phone(820, 1180),
};

/** Safari's AirPlay button, which Chromium doesn't have: the control row must fit it too. */
async function withAirPlay(page: Page) {
  await page.addInitScript(() => {
    const proto = HTMLVideoElement.prototype as HTMLVideoElement & { webkitShowPlaybackTargetPicker?: () => void };
    proto.webkitShowPlaybackTargetPicker = () => undefined;
  });
  await page.route("**/episodes/1/link*", (route) => route.fulfill({ json: { url: "/watch/video?token=ep-1-sub" } }));
}

const picture = (page: Page) => page.locator("video");
const paused = (page: Page) => picture(page).evaluate((v: HTMLVideoElement) => v.paused);

async function open(page: Page, locale: "en" | "pt" = "en") {
  await signIn(page, locale);
  await page.goto(`/${locale}/watch/stub/4/1`);
  await expect.poll(() => paused(page)).toBe(false);
}

const language = (page: Page) => page.getByRole("button", { name: /^(Language|Idioma): / });

for (const [name, screen] of Object.entries(SCREENS)) {
  test.describe(name, () => {
    test.use(screen);

    test("fits every control on one row, and its menus on the screen", async ({ page }) => {
      await withAirPlay(page);
      // Portuguese has the longer labels.
      await open(page, "pt");
      await page.getByRole("button", { name: "Pausar" }).tap();
      await expect(language(page)).toBeVisible();
      await expect(page.getByRole("button", { name: "AirPlay" })).toBeVisible();
      const row = await language(page).evaluate((el) =>
        [...el.parentElement!.querySelectorAll("button")]
          .map((b) => b.getBoundingClientRect())
          .filter((r) => r.width > 0)
          .map((r) => ({ top: r.top, left: r.left, right: r.right })),
      );
      expect(row).toHaveLength(6);
      expect(new Set(row.map((r) => r.top)).size).toBe(1);
      expect(Math.min(...row.map((r) => r.left))).toBeGreaterThanOrEqual(0);
      expect(Math.max(...row.map((r) => r.right))).toBeLessThanOrEqual(screen.viewport.width);

      for (const opener of [language(page), page.getByRole("button", { name: "Configurações" })]) {
        await opener.tap();
        await expect(page.getByRole("button", { name: "Fechar configurações" })).toBeInViewport({ ratio: 1 });
        await expect(page.getByRole("dialog", { name: "Configurações" })).toBeInViewport({ ratio: 1 });
        await page.getByRole("button", { name: "Fechar configurações" }).tap();
        await expect(page.getByRole("dialog", { name: "Configurações" })).toHaveCount(0);
      }
    });
  });
}

test.describe("touch", () => {
  test.use(SCREENS.phone);

  test("a tap on the picture shows and hides the controls, and only the button pauses", async ({ page }) => {
    await open(page);
    const pause = page.getByRole("button", { name: "Pause" });
    const controls = page.locator("div.transition-opacity", { has: pause });
    // They go by themselves after a moment.
    await expect(controls).toHaveCSS("opacity", "0", { timeout: 10_000 });

    // Where the pause button is, while it can't be seen: the tap only shows the controls.
    const { width, height } = page.viewportSize()!;
    await page.touchscreen.tap(width / 2, height / 2);
    await expect(controls).toHaveCSS("opacity", "1");
    expect(await paused(page)).toBe(false);

    await page.touchscreen.tap(width / 2, height / 4);
    await expect(controls).toHaveCSS("opacity", "0");
    expect(await paused(page)).toBe(false);

    await page.touchscreen.tap(width / 2, height / 4);
    await expect(controls).toHaveCSS("opacity", "1");
    await pause.tap();
    await expect.poll(() => paused(page)).toBe(true);
    await expect(page.getByRole("button", { name: "Play", exact: true })).toBeVisible();
  });

  test("the controls stay up during a long drag of the seek bar", async ({ page }) => {
    await open(page);
    await page.getByRole("button", { name: "Pause" }).waitFor();
    const bar = page.getByRole("slider", { name: "Seek" });
    const controls = page.locator("div.transition-opacity", { has: bar });
    await expect(controls).toHaveCSS("opacity", "1");
    // Past the three seconds after which untouched controls go.
    for (let second = 5; second < 14; second += 1) {
      await bar.fill(String(second));
      await page.waitForTimeout(500);
    }
    expect(await paused(page)).toBe(false);
    await expect(controls).toHaveCSS("opacity", "1");
  });
});

for (const [name, screen] of Object.entries(SCREENS)) {
  test.describe(`the end on a ${name}`, () => {
    test.use(screen);

    test("an episode can be played again after it ends", async ({ page }) => {
      await withAirPlay(page);
      await open(page);
      const end = () =>
        picture(page).evaluate((v: HTMLVideoElement) => {
          v.currentTime = v.duration - 0.3;
          return v.play();
        });
      const play = page.getByRole("button", { name: "Play", exact: true });
      const card = page.getByText("Up next: episode 2");

      await end();
      await page.getByRole("button", { name: "Cancel" }).tap();
      await expect(card).toBeVisible();
      await expect(language(page)).toBeVisible();
      const tops = await language(page).evaluate((el) =>
        [...el.parentElement!.querySelectorAll("button")].filter((b) => b.offsetWidth > 0).map((b) => b.getBoundingClientRect().top),
      );
      expect(tops).toHaveLength(7);
      expect(new Set(tops).size).toBe(1);
      await play.tap();
      await expect(card).toHaveCount(0);
      await expect.poll(() => paused(page)).toBe(false);

      // Or from an earlier moment: the card leaves and the button over the picture is back.
      await end();
      await page.getByRole("button", { name: "Cancel" }).tap();
      await page.getByRole("slider", { name: "Seek" }).fill("16");
      await expect(card).toHaveCount(0);
      await play.tap();
      await expect.poll(() => paused(page)).toBe(false);
      expect(await picture(page).evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThanOrEqual(16);
    });
  });
}
