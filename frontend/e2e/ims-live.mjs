// A real browser walkthrough of the new IMS app, using only its visible UI.
// It adds clearly labelled synthetic demo records to the new ims_ tables.
import assert from "node:assert/strict";
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const root = fileURLToPath(new URL("../..", import.meta.url));
const evidence = join(root, "documentation", "ims-evidence");
mkdirSync(evidence, { recursive: true });
const credentials = JSON.parse(
  readFileSync(
    join(root, "ORBIT_WORKSPACES/project_383/.local-access.json"),
    "utf8",
  ),
);
const browser = await chromium.launch({
  executablePath:
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  headless: true,
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  acceptDownloads: true,
});
const page = await context.newPage();
page.setDefaultTimeout(10000);
const report = {
  started_at: new Date().toISOString(),
  steps: [],
  accessibility: [],
  browser_errors: [],
  server_errors: [],
  downloads: [],
};
context.on("page", bindPage);
bindPage(page);
function bindPage(p) {
  p.on("pageerror", (error) => report.browser_errors.push(error.message));
  p.on("response", (response) => {
    if (response.status() >= 500)
      report.server_errors.push({
        path: new URL(response.url()).pathname,
        status: response.status(),
      });
  });
}
const stamp = String(Date.now()).slice(-7);
const student = {
  name: "Aditi Demo " + stamp,
  number: "DEMO-LIVE-" + stamp,
  email: "demo.aditi." + stamp + "@ims.example",
};
const teacher = {
  name: "Dr Kavya Demo " + stamp,
  email: "demo.kavya." + stamp + "@ims.example",
};
const course = {
  title: "Applied Computing Demo " + stamp,
  code: "DEMO-LIVE-CS" + stamp,
};
let facultyLogin;
let courseId;

async function step(name, action) {
  const started = Date.now();
  try {
    await action();
    report.steps.push({
      name,
      status: "passed",
      duration_ms: Date.now() - started,
    });
    console.log("PASS " + name);
  } catch (error) {
    report.steps.push({
      name,
      status: "failed",
      message: error.message,
      duration_ms: Date.now() - started,
    });
    await page
      .screenshot({
        path: join(evidence, "ims-walkthrough-failure.png"),
        fullPage: true,
        mask: [
          page.locator('input[type="password"]'),
          page.locator("#temporary-password"),
        ],
      })
      .catch(() => {});
    throw error;
  }
  writeFileSync(
    join(evidence, "ims-browser-results.json"),
    JSON.stringify(report, null, 2),
  );
}
async function closeDialog(p = page) {
  if (await p.getByRole("dialog").isVisible())
    await p.getByRole("button", { name: "Close dialog", exact: true }).click();
}
async function nav(name, p = page) {
  await closeDialog(p);
  await p.locator(".sidebar").getByRole("link", { name, exact: true }).click();
  const title =
    {
      Overview: "Institute overview",
      "Fees & payments": "Fees & payments",
      Timetable: "Weekly timetable",
    }[name] || name;
  await p.getByRole("heading", { name: title, exact: true }).waitFor();
  if (
    await p
      .getByRole("button", { name: "Reset filters", exact: true })
      .isVisible()
  )
    await p.getByRole("button", { name: "Reset filters", exact: true }).click();
}
async function search(value) {
  await page
    .getByRole("searchbox", { name: "Search records", exact: true })
    .fill(value);
}
async function submit(name) {
  await page
    .getByRole("dialog")
    .getByRole("button", { name, exact: true })
    .click();
  await page.getByRole("dialog").waitFor({ state: "hidden" });
}
async function fillStudent(name, number, email) {
  await page.getByLabel("Full name", { exact: true }).fill(name);
  await page.getByLabel("Admission number", { exact: true }).fill(number);
  await page.getByLabel("Email address", { exact: true }).fill(email);
  await page.getByLabel("Department", { exact: true }).fill("Computer Science");
  await page.getByLabel("Year of study", { exact: true }).fill("3");
}
async function fillCourse(title, code, capacity = 1, fee = "2200.50") {
  await page.getByLabel("Course title", { exact: true }).fill(title);
  await page.getByLabel("Course code", { exact: true }).fill(code);
  await page.getByLabel("Department", { exact: true }).fill("Computer Science");
  await page
    .getByLabel("Assigned faculty", { exact: true })
    .selectOption({ label: teacher.name });
  await page.getByLabel("Capacity", { exact: true }).fill(String(capacity));
  await page.getByLabel("Course fee", { exact: true }).fill(fee);
  await page.getByLabel("Weekday", { exact: true }).selectOption("Thursday");
  await page.getByLabel("Start time", { exact: true }).fill("10:00");
  await page.getByLabel("Room", { exact: true }).fill("DEMO-LAB");
}
async function chooseContaining(label, value, p = page) {
  const select = p.getByLabel(label, { exact: true });
  const option = select.locator("option").filter({ hasText: value }).first();
  await select.selectOption(await option.getAttribute("value"));
}
async function download(kind, label = "Download report") {
  const waiting = page.waitForEvent("download");
  await page.getByRole("button", { name: label, exact: true }).click();
  const file = await waiting;
  const destination = join(evidence, "ims-" + kind + "-" + stamp + ".csv");
  await file.saveAs(destination);
  assert.ok(readFileSync(destination, "utf8").length > 10);
  report.downloads.push({ kind, path: destination });
  return readFileSync(destination, "utf8");
}
async function accessibility(name, p = page) {
  const result = await new AxeBuilder({ page: p })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
    .analyze();
  const violations = result.violations.map((row) => ({
    id: row.id,
    impact: row.impact,
    nodes: row.nodes.map((node) => ({
      target: node.target,
      summary: node.failureSummary,
    })),
  }));
  report.accessibility.push({ page: name, violations });
  assert.equal(
    violations.length,
    0,
    "Accessibility issues on " +
      name +
      ": " +
      JSON.stringify(violations.slice(0, 2)),
  );
}

try {
  await step("Sign-in validation and administrator login", async () => {
    await page.goto("http://127.0.0.1:8090");
    await page
      .getByLabel("Email address", { exact: true })
      .fill(credentials.admin.email);
    await page
      .getByLabel("Password", { exact: true })
      .fill("incorrect-demo-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page
      .getByText("Email or password is incorrect", { exact: true })
      .waitFor();
    await page
      .getByLabel("Password", { exact: true })
      .fill(credentials.admin.password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page
      .getByRole("heading", { name: "Institute overview", exact: true })
      .waitFor();
  });
  await step(
    "Dashboard refresh, help, alerts and navigation buttons",
    async () => {
      await page
        .getByRole("button", { name: "Refresh institute data", exact: true })
        .click();
      await page
        .getByRole("button", { name: "Open help", exact: true })
        .click();
      await page.getByRole("button", { name: "Got it", exact: true }).click();
      await page
        .getByRole("button", { name: "View institute alerts", exact: true })
        .click();
      await page
        .getByRole("button", { name: "Open reports", exact: true })
        .click();
      await nav("Overview");
      await accessibility("Dashboard");
      await page
        .getByRole("button", { name: "View timetable", exact: true })
        .click();
      await nav("Overview");
      await page
        .getByRole("button", { name: "View all students", exact: true })
        .click();
    },
  );
  await step("Student search, pagination, filters and cancel", async () => {
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await page.getByRole("button", { name: "Previous", exact: true }).click();
    await search("no matching demo record");
    await page.getByText("No records to show", { exact: true }).waitFor();
    await page
      .getByRole("button", { name: "Reset filters", exact: true })
      .click();
    await page
      .getByLabel("All departments", { exact: true })
      .selectOption("Computer Science");
    await page
      .getByLabel("All statuses", { exact: true })
      .selectOption("active");
    await page
      .getByRole("button", { name: "Reset filters", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Add student", exact: true })
      .click();
    await page.getByRole("button", { name: "Cancel", exact: true }).click();
    await accessibility("Students");
  });
  await step(
    "Student add, field validation, duplicate rejection and edit",
    async () => {
      await page
        .getByRole("button", { name: "Add student", exact: true })
        .click();
      await fillStudent(student.name, student.number, student.email);
      await page.getByLabel("Year of study", { exact: true }).fill("0");
      await page
        .getByRole("button", { name: "Save student", exact: true })
        .click();
      assert.equal(
        await page
          .getByLabel("Year of study", { exact: true })
          .evaluate((element) => element.validity.valid),
        false,
      );
      await page.getByLabel("Year of study", { exact: true }).fill("3");
      await submit("Save student");
      await search(student.number);
      await page
        .getByRole("button", { name: "Edit " + student.name, exact: true })
        .click();
      student.name += " Updated";
      await page.getByLabel("Full name", { exact: true }).fill(student.name);
      await submit("Save student");
      await page
        .getByRole("button", { name: "View " + student.name, exact: true })
        .click();
      await page
        .getByRole("heading", { name: student.name, exact: true })
        .waitFor();
      await page
        .getByRole("button", { name: "Edit student", exact: true })
        .click();
      await page.getByRole("button", { name: "Cancel", exact: true }).click();
      await page
        .getByRole("button", { name: "Add student", exact: true })
        .click();
      await fillStudent(
        "Duplicate Demo",
        student.number,
        "demo.duplicate." + stamp + "@ims.example",
      );
      await page
        .getByRole("button", { name: "Save student", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: "duplicate" })
        .waitFor();
      await closeDialog();
      const csv = await download("students", "Export CSV");
      assert.ok(csv.includes(student.number));
    },
  );
  await step("Faculty creation, edit, search and login creation", async () => {
    await nav("Faculty");
    await accessibility("Faculty");
    await page
      .getByRole("button", { name: "Add faculty", exact: true })
      .click();
    await page.getByLabel("Full name", { exact: true }).fill(teacher.name);
    await page.getByLabel("Email address", { exact: true }).fill(teacher.email);
    await page
      .getByLabel("Department", { exact: true })
      .fill("Computer Science");
    await submit("Save faculty member");
    await search(teacher.name);
    await page
      .getByRole("button", { name: "Edit " + teacher.name, exact: true })
      .click();
    await page.getByLabel("Phone (optional)").fill("0000000000");
    await submit("Save faculty member");
    await page
      .getByRole("button", { name: "Create login", exact: true })
      .click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Create login", exact: true })
      .click();
    await page
      .getByRole("heading", { name: "Faculty login is ready", exact: true })
      .waitFor();
    facultyLogin = {
      email: await page.getByLabel("Login email", { exact: true }).inputValue(),
      password: await page
        .getByLabel("Temporary password", { exact: true })
        .inputValue(),
    };
    await page
      .getByRole("button", { name: "Copy password", exact: true })
      .click();
    await page.getByRole("button", { name: "Done", exact: true }).click();
  });
  await step(
    "Course creation, cards/table toggle, detail and timetable",
    async () => {
      await nav("Courses");
      await accessibility("Courses");
      await page
        .getByRole("button", { name: "Add course", exact: true })
        .click();
      await fillCourse(course.title, course.code);
      await submit("Save course");
      await search(course.code);
      courseId = await page
        .getByRole("button", { name: "View course", exact: true })
        .getAttribute("data-id");
      await page.getByRole("button", { name: "Table", exact: true }).click();
      await page.getByRole("button", { name: "Cards", exact: true }).click();
      await page
        .getByRole("button", { name: "View course", exact: true })
        .click();
      await page
        .getByRole("button", { name: "View enrollments", exact: true })
        .click();
      await page.getByText("No records to show", { exact: true }).waitFor();
      await nav("Timetable");
      await accessibility("Timetable");
      await search(course.title);
      await page
        .getByRole("heading", { name: course.title, exact: true })
        .waitFor();
      await page.evaluate(() => {
        window.print = () => {
          window.__printCalled = true;
        };
      });
      await page
        .getByRole("button", { name: "Print timetable", exact: true })
        .click();
      assert.equal(await page.evaluate(() => window.__printCalled), true);
      await page
        .getByRole("button", { name: "Manage courses", exact: true })
        .click();
    },
  );
  await step(
    "Enrollment creation and duplicate/capacity rejection",
    async () => {
      await nav("Enrollments");
      await page
        .getByRole("button", { name: "Enroll student", exact: true })
        .click();
      await chooseContaining("Student", student.name);
      await chooseContaining("Course", course.title);
      await submit("Save enrollment");
      await search(student.number);
      await page
        .getByRole("button", { name: "Enroll student", exact: true })
        .click();
      await chooseContaining("Student", student.name);
      await chooseContaining("Course", course.title);
      await page
        .getByRole("button", { name: "Save enrollment", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: /capacity|duplicate/ })
        .waitFor();
      await closeDialog();
      await accessibility("Enrollments");
    },
  );
  await step("Attendance mark-all, save, revise and persistence", async () => {
    await nav("Attendance");
    await page.getByLabel("Course", { exact: true }).selectOption(courseId);
    await page
      .getByRole("button", { name: "Mark all present", exact: true })
      .click();
    await page
      .getByLabel("Attendance for " + student.name, { exact: true })
      .selectOption("late");
    await page
      .getByRole("button", { name: "Save attendance", exact: true })
      .click();
    await page.getByText("Attendance saved.", { exact: true }).waitFor();
    await page.reload();
    await page.getByLabel("Course", { exact: true }).selectOption(courseId);
    assert.equal(
      await page
        .getByLabel("Attendance for " + student.name, { exact: true })
        .inputValue(),
      "late",
    );
    await page
      .getByLabel("Attendance for " + student.name, { exact: true })
      .selectOption("absent");
    await page
      .getByRole("button", { name: "Save attendance", exact: true })
      .click();
    await page.getByText("Attendance saved.", { exact: true }).waitFor();
    await accessibility("Attendance");
  });
  await step(
    "Fee installments, balance validation, history and printable receipt",
    async () => {
      await nav("Fees & payments");
      await page
        .getByLabel("All courses", { exact: true })
        .selectOption(courseId);
      await page
        .getByLabel("Payment status", { exact: true })
        .selectOption("due");
      await page
        .getByRole("button", { name: "Record payment", exact: true })
        .last()
        .click();
      await page.getByLabel("Amount received", { exact: true }).fill("2200.51");
      await page
        .getByRole("button", { name: "Save payment", exact: true })
        .click();
      assert.equal(
        await page
          .getByLabel("Amount received", { exact: true })
          .evaluate((element) => element.validity.valid),
        false,
      );
      await page.getByLabel("Amount received", { exact: true }).fill("1000.25");
      await page
        .getByLabel("Reference (optional)")
        .fill("Synthetic browser walkthrough");
      await submit("Save payment");
      await page
        .getByRole("button", { name: "Payment history", exact: true })
        .click();
      const popupPromise = context.waitForEvent("page");
      await page
        .getByRole("link", { name: "View receipt", exact: true })
        .first()
        .click();
      const receipt = await popupPromise;
      await receipt.waitForLoadState();
      assert.ok(
        (await receipt.locator("body").innerText()).includes("1,000.25"),
      );
      await receipt.evaluate(() => {
        window.print = () => {
          window.__printCalled = true;
        };
      });
      await receipt
        .getByRole("button", { name: "Print receipt", exact: true })
        .click();
      assert.equal(await receipt.evaluate(() => window.__printCalled), true);
      await receipt.screenshot({
        path: join(evidence, "ims-receipt.png"),
        fullPage: true,
      });
      await receipt.close();
      await page
        .getByRole("button", { name: "Student balances", exact: true })
        .click();
      await page
        .getByRole("button", { name: "Record payment", exact: true })
        .last()
        .click();
      await page.getByLabel("Amount received", { exact: true }).fill("1200.25");
      await submit("Save payment");
      await page
        .getByRole("button", { name: "Student balances", exact: true })
        .click();
      await page
        .getByLabel("Payment status", { exact: true })
        .selectOption("paid");
      await page.getByText("Paid", { exact: true }).last().waitFor();
      await accessibility("Fees");
    },
  );
  await step(
    "History protection blocks destructive record deletion",
    async () => {
      await nav("Students");
      await search(student.number);
      await page
        .getByRole("button", { name: "Delete " + student.name, exact: true })
        .click();
      await page
        .getByRole("button", { name: "Delete record", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: "enrollments" })
        .waitFor();
      await closeDialog();
      await nav("Enrollments");
      await search(student.number);
      await page.getByRole("button", { name: /Remove enrollment/ }).click();
      await page
        .getByRole("button", { name: "Delete record", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: "history" })
        .waitFor();
      await closeDialog();
      await nav("Courses");
      await search(course.code);
      await page
        .getByRole("button", { name: "Delete " + course.title, exact: true })
        .click();
      await page
        .getByRole("button", { name: "Delete record", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: "enrollments" })
        .waitFor();
      await closeDialog();
      await nav("Faculty");
      await search(teacher.name);
      await page
        .getByRole("button", { name: "Delete " + teacher.name, exact: true })
        .click();
      await page
        .getByRole("button", { name: "Delete record", exact: true })
        .click();
      await page
        .getByRole("dialog")
        .getByRole("alert")
        .filter({ hasText: "linked" })
        .waitFor();
      await closeDialog();
    },
  );
  await step(
    "All six report types, filters, CSV downloads and preview",
    async () => {
      await nav("Reports");
      for (const kind of [
        "attendance",
        "low-attendance",
        "students",
        "courses",
        "enrollments",
        "fees",
      ]) {
        await page.getByLabel("Report", { exact: true }).selectOption(kind);
        if (await page.getByLabel("Course", { exact: true }).isVisible())
          await page
            .getByLabel("Course", { exact: true })
            .selectOption(courseId);
        if (kind === "students")
          await page
            .getByLabel("Department", { exact: true })
            .selectOption("Computer Science");
        const csv = await download(kind);
        if (
          ["attendance", "low-attendance", "enrollments", "fees"].includes(kind)
        )
          assert.ok(csv.includes(student.number));
      }
      await accessibility("Reports");
    },
  );
  await step(
    "Institute settings persist and validate account forms",
    async () => {
      await nav("Settings");
      await page
        .getByLabel("Institute name", { exact: true })
        .fill("Northstar Institute of Technology");
      await page.getByLabel("Low attendance threshold (%)").fill("80");
      await page
        .getByRole("button", { name: "Save institute settings", exact: true })
        .click();
      await page
        .getByText("Institute settings saved.", { exact: true })
        .waitFor();
      await page.reload();
      await page.getByLabel("Institute name", { exact: true }).waitFor();
      assert.equal(
        await page.getByLabel("Institute name", { exact: true }).inputValue(),
        "Northstar Institute of Technology",
      );
      await page
        .getByLabel("Institute name", { exact: true })
        .fill("Northstar Institute");
      await page.getByLabel("Low attendance threshold (%)").fill("75");
      await page
        .getByRole("button", { name: "Save institute settings", exact: true })
        .click();
      await page
        .getByText("Institute settings saved.", { exact: true })
        .waitFor();
      await page
        .getByLabel("Current password", { exact: true })
        .fill("incorrect-password");
      await page
        .getByLabel("New password", { exact: true })
        .fill("NotTheNewPassword123!");
      await page
        .getByLabel("Confirm new password", { exact: true })
        .fill("NotTheNewPassword123!");
      await page
        .getByRole("button", { name: "Change password", exact: true })
        .click();
      await page
        .getByText("Current password is incorrect", { exact: true })
        .waitFor();
      await accessibility("Settings");
    },
  );
  await step("Successful deletion of unlinked demo records", async () => {
    await nav("Students");
    await page
      .getByRole("button", { name: "Add student", exact: true })
      .click();
    const tempName = "Removable Demo " + stamp;
    await fillStudent(
      tempName,
      "DEMO-TEMP-" + stamp,
      "demo.remove." + stamp + "@ims.example",
    );
    await submit("Save student");
    await search(tempName);
    await page
      .getByRole("button", { name: "Delete " + tempName, exact: true })
      .click();
    await page
      .getByRole("button", { name: "Keep record", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Delete " + tempName, exact: true })
      .click();
    await submit("Delete record");
    await page.getByText("No records to show", { exact: true }).waitFor();
    await nav("Faculty");
    await page
      .getByRole("button", { name: "Add faculty", exact: true })
      .click();
    await page.getByLabel("Full name", { exact: true }).fill(tempName);
    await page
      .getByLabel("Email address", { exact: true })
      .fill("demo.remove.faculty." + stamp + "@ims.example");
    await page
      .getByLabel("Department", { exact: true })
      .fill("Demo Department");
    await submit("Save faculty member");
    await search(tempName);
    await page
      .getByRole("button", { name: "Delete " + tempName, exact: true })
      .click();
    await submit("Delete record");
    await nav("Courses");
    await page.getByRole("button", { name: "Add course", exact: true }).click();
    await fillCourse(tempName, "DEMO-TEMP-CS" + stamp, 2, "0");
    await submit("Save course");
    await search("DEMO-TEMP-CS" + stamp);
    await page
      .getByRole("button", { name: "Edit " + tempName, exact: true })
      .click();
    await page.getByLabel("Room", { exact: true }).fill("DEMO-ROOM-2");
    await submit("Save course");
    await page
      .getByRole("button", { name: "Delete " + tempName, exact: true })
      .click();
    await submit("Delete record");
  });
  await step(
    "Faculty roster scope, attendance and password change",
    async () => {
      const staffContext = await browser.newContext({
        viewport: { width: 1366, height: 900 },
      });
      staffContext.on("page", bindPage);
      const staff = await staffContext.newPage();
      staff.setDefaultTimeout(10000);
      await staff.goto("http://127.0.0.1:8090");
      await staff
        .getByLabel("Email address", { exact: true })
        .fill(facultyLogin.email);
      await staff
        .getByLabel("Password", { exact: true })
        .fill(facultyLogin.password);
      await staff.getByRole("button", { name: "Sign in", exact: true }).click();
      await staff
        .getByRole("heading", { name: "Institute overview", exact: true })
        .waitFor();
      assert.equal(
        await staff
          .getByRole("link", { name: "Fees & payments", exact: true })
          .count(),
        0,
      );
      await nav("Students", staff);
      assert.equal(
        await staff
          .getByRole("button", { name: "Add student", exact: true })
          .count(),
        0,
      );
      assert.ok(
        (await staff.locator("main").innerText()).includes(student.name),
      );
      assert.ok(
        !(await staff.locator("main").innerText()).includes("Aanya Sharma"),
      );
      await nav("Attendance", staff);
      await staff
        .getByLabel("Attendance for " + student.name, { exact: true })
        .selectOption("present");
      await staff
        .getByRole("button", { name: "Save attendance", exact: true })
        .click();
      await staff.getByText("Attendance saved.", { exact: true }).waitFor();
      await nav("Settings", staff);
      assert.equal(
        await staff
          .getByRole("button", { name: "Save institute settings", exact: true })
          .count(),
        0,
      );
      await staff
        .getByLabel("Current password", { exact: true })
        .fill(facultyLogin.password);
      const nextPassword = facultyLogin.password + "Aa1!";
      await staff
        .getByLabel("New password", { exact: true })
        .fill(nextPassword);
      await staff
        .getByLabel("Confirm new password", { exact: true })
        .fill(nextPassword);
      await staff
        .getByRole("button", { name: "Change password", exact: true })
        .click();
      await staff
        .getByRole("button", { name: "Sign in", exact: true })
        .waitFor();
      await staff
        .getByLabel("Email address", { exact: true })
        .fill(facultyLogin.email);
      await staff.getByLabel("Password", { exact: true }).fill(nextPassword);
      await staff.getByRole("button", { name: "Sign in", exact: true }).click();
      await staff
        .getByRole("heading", { name: "Settings", exact: true })
        .waitFor();
      await staff
        .getByRole("button", { name: "Sign out", exact: true })
        .click();
      await staff
        .getByRole("button", { name: "Sign in", exact: true })
        .waitFor();
      await staffContext.close();
    },
  );
  await step("Faculty reset login control", async () => {
    await nav("Faculty");
    await search(teacher.name);
    await page
      .getByRole("button", { name: "Reset login", exact: true })
      .click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: "Reset login", exact: true })
      .click();
    await page
      .getByRole("heading", { name: "Faculty login is ready", exact: true })
      .waitFor();
    await page.getByRole("button", { name: "Done", exact: true }).click();
  });
  await step(
    "Responsive navigation, mobile layout and keyboard dialog dismissal",
    async () => {
      await nav("Overview");
      await page.screenshot({
        path: join(evidence, "ims-dashboard-desktop.png"),
        fullPage: true,
      });
      await page.setViewportSize({ width: 390, height: 844 });
      await page
        .getByRole("button", { name: "Toggle navigation", exact: true })
        .click();
      await page
        .locator(".sidebar")
        .getByRole("link", { name: "Students", exact: true })
        .click();
      await page
        .getByRole("heading", { name: "Students", exact: true })
        .waitFor();
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= window.innerWidth,
        ),
      );
      await page.screenshot({
        path: join(evidence, "ims-students-mobile.png"),
        fullPage: true,
      });
      await page
        .getByRole("button", { name: "Add student", exact: true })
        .click();
      await page.keyboard.press("Escape");
      await page.getByRole("dialog").waitFor({ state: "hidden" });
      await accessibility("Mobile students");
      await page.setViewportSize({ width: 1440, height: 1000 });
    },
  );
  await step("Logout and fresh administrator sign-in", async () => {
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await page.getByRole("button", { name: "Sign in", exact: true }).waitFor();
    await accessibility("Login");
    await page
      .getByLabel("Email address", { exact: true })
      .fill(credentials.admin.email);
    await page
      .getByLabel("Password", { exact: true })
      .fill(credentials.admin.password);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page
      .getByRole("heading", { name: "Students", exact: true })
      .waitFor();
    await nav("Overview");
    assert.deepEqual(report.browser_errors, []);
    assert.deepEqual(report.server_errors, []);
  });
  report.finished_at = new Date().toISOString();
  report.result = "passed";
  report.synthetic_record = {
    admission_no: student.number,
    course_code: course.code,
  };
} catch (error) {
  report.result = "failed";
  console.error(error.message);
  process.exitCode = 1;
} finally {
  writeFileSync(
    join(evidence, "ims-browser-results.json"),
    JSON.stringify(report, null, 2),
  );
  await browser.close();
}
