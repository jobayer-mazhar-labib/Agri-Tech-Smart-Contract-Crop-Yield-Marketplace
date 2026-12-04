import puppeteer from "puppeteer-core";
const WEB = "http://localhost:3000", PW = "AgriDemo#2026";
const browser = await puppeteer.launch({ executablePath: "/usr/bin/google-chrome", args: ["--no-sandbox"], headless: true });
const page = await browser.newPage();
await page.setViewport({ width: 1360, height: 900 });
const problems = [];
page.on("console", (m) => { if (m.type() === "error") problems.push("console: " + m.text()); });
page.on("pageerror", (e) => problems.push("pageerror: " + e.message));
let n = 0;
const shot = async (name) => { await new Promise(r => setTimeout(r, 500)); await page.screenshot({ path: `shots/${String(++n).padStart(2, "0")}-${name}.png`, fullPage: true }); };
const ok = (label, cond) => { console.log(`${cond ? "PASS" : "FAIL"}  ${label}`); if (!cond) process.exitCode = 1; };
const text = () => page.evaluate(() => document.body.innerText);
const waitText = (t, timeout = 15000) => page.waitForFunction((t) => document.body.innerText.toLowerCase().includes(t.toLowerCase()), { timeout }, t);
const clickButton = async (label) => {
  const handle = await page.evaluateHandle((label) => [...document.querySelectorAll("button,a")].find((b) => b.innerText.trim().startsWith(label)), label);
  await handle.asElement().click();
};
const login = async (user, pw) => {
  await page.goto(WEB + "/login", { waitUntil: "networkidle0" });
  const inputs = await page.$$("input");
  await inputs[0].type(user); await inputs[1].type(pw);
  await clickButton("Log in");
};
const logout = async () => { await clickButton("Log out"); await page.waitForFunction(() => location.pathname === "/login"); };

// --- protected route + bad login
await page.goto(WEB + "/marketplace", { waitUntil: "networkidle0" });
await page.waitForFunction(() => location.pathname === "/login");
ok("unauthenticated visit to /marketplace redirects to /login", true);
await login("demo_buyer", "wrong-password");
await waitText("Wrong username or password.");
ok("invalid login shows an error", true);
await shot("login-error");
await login("demo_agent", PW);
await waitText("Field agents use the Agri-Tech mobile app");
ok("agent account is refused by the web portal", true);

// --- buyer
await login("demo_buyer", PW);
await page.waitForFunction(() => location.pathname === "/dashboard");
await waitText("Welcome, Demo Buyer");
ok("buyer login lands on the buyer dashboard", true);
await shot("buyer-dashboard");
await page.goto(WEB + "/admin", { waitUntil: "networkidle0" });
await page.waitForFunction(() => location.pathname === "/dashboard");
ok("buyer opening /admin is sent back to the buyer dashboard", true);

await page.goto(WEB + "/marketplace", { waitUntil: "networkidle0" });
await waitText("listings");
ok("marketplace shows listings", (await page.$$("main ul li")).length >= 6);
await shot("marketplace");
await page.type('input[type="search"]', "rice");
await waitText("1 listings");
ok("search narrows the list to Rice", (await text()).includes("Rice") && (await page.$$("main ul li")).length === 1);
await clickButton("Clear filters");
const selects = await page.$$("main select");
await selects[2].select("B");
await page.waitForFunction(() => [...document.querySelectorAll("main ul li")].every((li) => li.innerText.includes("Grade B")) && document.querySelectorAll("main ul li").length > 0);
ok("grade filter shows only Grade B listings", true);
await selects[2].select("");
const numbers = await page.$$('main input[type="number"]');
await numbers[0].type("500"); await numbers[1].type("600");
await waitText("No listings match these filters");
ok("empty search result state is shown", true);
await shot("marketplace-empty");
await clickButton("Clear filters");
await selects[3].select("price_per_kg");
await page.waitForFunction(() => document.querySelector("main ul li")?.innerText.includes("Potato"));
ok("sort by price puts the cheapest (Potato) first", true);

await page.click("main ul li a");
await waitText("Place a bulk order");
await shot("listing-detail");
await clickButton("Review order");
await waitText("Enter a quantity greater than 0.");
ok("empty order form shows validation messages", (await text()).includes("Enter the full delivery address."));
await page.type('main input[type="number"]', "999999");
await page.type("main textarea", "Kawran Bazar, Dhaka");
await clickButton("Review order");
ok("quantity above stock is refused in the form", (await text()).includes("is available."));
await page.$eval('main input[type="number"]', (el) => (el.value = ""));
await page.click('main input[type="number"]', { clickCount: 3 }); await page.keyboard.press("Backspace");
await page.type('main input[type="number"]', "100");
await clickButton("Review order");
await waitText("Check your order");
await shot("order-review");
await clickButton("Place order");
await page.waitForFunction(() => location.pathname.startsWith("/orders/"));
await waitText("Transaction history");
await waitText("Simulated payment placed in escrow");
const orderPath = new URL(page.url()).pathname;
ok("order placed; tracking page shows escrow hold", (await text()).includes("Awaiting delivery"));
await shot("order-placed");
await page.goto(WEB + "/escrow", { waitUntil: "networkidle0" });
await waitText("Funds held, awaiting delivery");
ok("buyer escrow page lists the held amount", (await text()).includes("No real money"));
await shot("buyer-escrow");
await logout();

// --- admin
await login("demo_admin", PW);
await page.waitForFunction(() => location.pathname === "/admin");
await waitText("Needs attention");
ok("admin login lands on the admin dashboard", true);
await shot("admin-dashboard");
await page.goto(WEB + "/admin/agents", { waitUntil: "networkidle0" });
await waitText("demo_agent_pending");
await shot("admin-agents");
await page.goto(WEB + orderPath.replace("/orders/", "/admin/orders/"), { waitUntil: "networkidle0" });
await waitText("Mark as delivered");
await clickButton("Mark as delivered");
await waitText("Waiting for the buyer to confirm delivery.");
ok("admin marks the order delivered", true);
await page.goto(WEB + "/admin/batches", { waitUntil: "networkidle0" });
await waitText("Crop batches");
await shot("admin-batches");
await page.goto(WEB + "/admin/analytics", { waitUntil: "networkidle0" });
await waitText("Registered quantity by crop");
await shot("admin-analytics");
await page.goto(WEB + "/admin/audit", { waitUntil: "networkidle0" });
await waitText("order.placed");
await clickButton("Verify chain");
await waitText("Chain intact");
ok("audit page verifies the chain", true);
await shot("admin-audit");
await logout();

// --- buyer confirms
await login("demo_buyer", PW);
await page.waitForFunction(() => location.pathname === "/dashboard");
await page.goto(WEB + orderPath, { waitUntil: "networkidle0" });
await waitText("I received the goods");
await clickButton("I received the goods");
await waitText("Simulated funds released to seller");
await waitText("Completed");
ok("buyer confirms delivery; escrow shows the release", true);
await shot("order-completed");
await page.goto(WEB + "/profile", { waitUntil: "networkidle0" });
await waitText("Member since");
await page.type("main input", " Jr");
await clickButton("Save changes");
await waitText("Profile saved.");
ok("profile update saves", true);

// --- phone-sized layout
await page.setViewport({ width: 390, height: 844, isMobile: true });
await page.goto(WEB + "/marketplace", { waitUntil: "networkidle0" });
await waitText("listings");
const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
ok("no sideways scrolling at 390px wide", !overflow);
await shot("mobile-marketplace");
await page.goto(WEB + "/orders", { waitUntil: "networkidle0" });
await waitText("My orders");
ok("orders page at 390px does not overflow the page", !(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)));
await shot("mobile-orders");

console.log(problems.length ? "BROWSER ERRORS:\n" + [...new Set(problems)].join("\n") : "No unexpected browser console errors.");
await browser.close();
