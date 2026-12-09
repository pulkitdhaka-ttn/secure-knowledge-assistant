const { test, expect } = require("@playwright/test");
const { CASES, UNKNOWN } = require("./cases");

const KEYS = {
  hr: process.env.API_KEY_HR || "hr_key",
  finance: process.env.API_KEY_FINANCE || "finance_key",
  general: process.env.API_KEY_GENERAL || "general_key",
  bad: "not-a-real-key",
  none: "",
};

// How long each answer stays on screen, and how fast the question is typed.
const PAUSE_MS = Number(process.env.PAUSE_MS || 4000);
const TYPE_DELAY = Number(process.env.TYPE_DELAY || 12);

const norm = (s) => s.toLowerCase().replace(/\s+/g, " ").trim();

async function showCase(page, c) {
  const label = `Case ${c.id}  ·  ${c.key === "none" ? "no key" : c.key + " key"}`;
  await page.evaluate((text) => {
    let banner = document.getElementById("case-banner");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "case-banner";
      banner.style.cssText = [
        "position:fixed", "top:12px", "right:12px", "z-index:20",
        "background:#1c2333", "color:#fff", "padding:8px 12px",
        "border-radius:8px", "font:600 14px/1.2 system-ui,sans-serif",
      ].join(";");
      document.body.appendChild(banner);
    }
    banner.textContent = text;
  }, label);
}

test("every question from test_questions_all.md", async ({ page }) => {
  test.setTimeout(90 * 60 * 1000);
  await page.goto("/");
  await expect(page.locator("#ask-btn")).toBeEnabled();
  await page.waitForTimeout(1500);

  for (const c of CASES) {
    await test.step(`Case ${c.id}: ${c.q}`, async () => {
      await showCase(page, c);

      const keyBox = page.locator("#api-key");
      if (c.key === "none") {
        await keyBox.evaluate((el) => el.removeAttribute("required"));
        await keyBox.fill("");
      } else {
        await keyBox.fill(KEYS[c.key]);
      }

      const question = page.locator("#question");
      await question.fill("");
      await question.pressSequentially(c.q, { delay: TYPE_DELAY });
      await page.locator("#ask-btn").click();

      const card = page.locator("#results .card").first();
      await expect(card).not.toHaveClass(/pending/, { timeout: 180 * 1000 });
      await card.evaluate((el) => el.scrollIntoView({ block: "center" }));

      const answer = norm(await card.locator(".a").innerText());
      const citation = (await card.locator(".citation").count())
        ? norm(await card.locator(".citation").innerText())
        : "";
      // Answer and citation together, matching the API suite, and never the question text.
      const shown = `${answer} ${citation}`;

      if (c.error) {
        await expect.soft(card, `case ${c.id}`).toHaveClass(/error/);
        expect.soft(answer, `case ${c.id}`).toContain(norm(c.error));
      } else if (c.unknown) {
        await expect.soft(card, `case ${c.id}`).toHaveClass(/unknown/);
        expect.soft(answer, `case ${c.id} should be the standard refusal`).toBe(norm(UNKNOWN));
        await expect.soft(card.locator(".citation"), `case ${c.id} refusal cites nothing`).toHaveCount(0);
      } else if (c.has || c.cites) {
        await expect.soft(card, `case ${c.id}`).not.toHaveClass(/unknown|error/);
        for (const fragment of c.has || []) {
          expect.soft(shown, `case ${c.id} should contain "${fragment}"`).toContain(norm(fragment));
        }
        // Same rule as the API suite: a citation fragment may sit in the answer or the citation line.
        for (const fragment of c.cites || []) {
          expect.soft(shown, `case ${c.id} should cite "${fragment}"`).toContain(norm(fragment));
        }
      }
      for (const fragment of c.not || []) {
        expect.soft(shown, `case ${c.id} must not contain "${fragment}"`).not.toContain(norm(fragment));
      }

      await page.waitForTimeout(PAUSE_MS);
    });
  }
});
