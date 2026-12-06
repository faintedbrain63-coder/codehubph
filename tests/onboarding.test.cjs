const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../static/js/onboarding.js"), "utf8");
const appSource = fs.readFileSync(path.join(__dirname, "../static/js/app.js"), "utf8");
const template = fs.readFileSync(path.join(__dirname, "../templates/partials/_onboarding.html"), "utf8");

function element(extra = {}) {
  const listeners = {};
  const attributes = new Map();
  const classes = new Set();
  return {
    hidden: false, textContent: "", dataset: {}, listeners,
    classList: { add: key => classes.add(key), remove: key => classes.delete(key), contains: key => classes.has(key) },
    addEventListener(name, callback) { (listeners[name] ??= []).push(callback); },
    fire(name, event = {}) {
      event.preventDefault = function () { this.defaultPrevented = true; };
      (listeners[name] || []).forEach(callback => callback(event));
      return event;
    },
    getAttribute: key => attributes.get(key),
    hasAttribute: key => attributes.has(key),
    setAttribute: (key, value) => attributes.set(key, value),
    removeAttribute: key => attributes.delete(key),
    querySelector: () => null, focus() { this.focused = true; },
    ...extra,
  };
}

function start({ autostart = true, bootstrap = true, reply = () => Promise.resolve({ status: 204 }),
  clock = { setTimeout, clearTimeout } } = {}) {
  const steps = [1, 2, 3, 4].map(() => element({ querySelector: () => element() }));
  const finish = element({ innerHTML: "Get started" });
  if (/\bdata-no-loading\b/.test(template.match(/<button[^>]*data-onboarding-last[^>]*>/)[0])) {
    finish.setAttribute("data-no-loading", "");
  }
  const form = element({
    action: "/account/onboarding/done/",
    querySelector: selector => selector === "[type=submit]" || (
      selector.includes("aria-busy") && finish.getAttribute("aria-busy") === "true" && !finish.hasAttribute("data-no-loading")
    ) ? finish : null,
  });
  const parts = {
    "[data-onboarding-form]": form,
    "[data-onboarding-back]": element(), "[data-onboarding-next]": element(),
    "[data-onboarding-last]": finish, "[data-onboarding-progress]": element(),
    "[data-onboarding-error]": element({ hidden: true }),
  };
  const modal = element({
    hasAttribute: name => name === "data-onboarding-autostart" && autostart,
    querySelector: selector => parts[selector],
    querySelectorAll: () => steps,
  });
  const state = { shown: 0, hidden: 0, posts: [] };
  const dialog = { show() { state.shown++; modal.fire("show.bs.modal"); }, hide() { state.hidden++; modal.fire("hidden.bs.modal"); } };
  const window = { addEventListener() {} };
  if (bootstrap) window.bootstrap = { Modal: { getOrCreateInstance: () => dialog } };
  const document = element({
    readyState: "loading", documentElement: element(),
    getElementById: id => (id === "onboarding" ? modal : null),
    querySelectorAll: selector => selector === "form" ? [form] : [],
  });
  const js = vm.createContext({
    window, document, FormData: class {}, AbortController, ...clock,
    fetch: (url, options) => { state.posts.push({ url, options }); return reply(options); },
  });
  vm.runInContext(appSource, js);
  vm.runInContext(source, js);
  document.fire("DOMContentLoaded");
  return { modal, steps, parts, state, finish, form };
}

const settle = () => new Promise(resolve => setImmediate(resolve));

test("opens automatically for first-time customers and walks through every step", () => {
  const { steps, parts, state } = start();
  assert.equal(state.shown, 1);
  assert.deepEqual(steps.map(s => s.hidden), [false, true, true, true]);
  assert.equal(parts["[data-onboarding-back]"].hidden, true);
  for (let i = 0; i < 3; i++) parts["[data-onboarding-next]"].fire("click");
  assert.deepEqual(steps.map(s => s.hidden), [true, true, true, false]);
  assert.equal(parts["[data-onboarding-next]"].hidden, true);
  assert.equal(parts["[data-onboarding-last]"].hidden, false);
  assert.equal(parts["[data-onboarding-progress]"].textContent, "Step 4 of 4");
  parts["[data-onboarding-back]"].fire("click");
  assert.equal(parts["[data-onboarding-progress]"].textContent, "Step 3 of 4");
});

test("finishing saves once, closes the tutorial and leaves the button ready for replay", async () => {
  const { modal, form, finish, state } = start();
  for (let i = 0; i < 3; i++) modal.querySelector("[data-onboarding-next]").fire("click");
  const event = form.fire("submit", { submitter: finish });
  assert.equal(event.defaultPrevented, true);
  assert.equal(state.posts.length, 1);
  assert.equal(state.posts[0].url, "/account/onboarding/done/");
  assert.equal(state.posts[0].options.headers["X-Requested-With"], "fetch");
  await settle();
  assert.equal(state.hidden, 1);
  assert.equal(finish.innerHTML, "Get started");
  assert.equal(finish.hasAttribute("aria-busy"), false);

  modal.fire("show.bs.modal");
  form.fire("submit", { submitter: finish });
  assert.equal(state.hidden, 2);
  assert.equal(state.posts.length, 1);
});

test("a failed completion leaves the button usable for a retry", async () => {
  let attempts = 0;
  const { form, finish, parts, state } = start({
    reply: () => Promise.resolve({ status: ++attempts === 1 ? 503 : 204 }),
  });
  form.fire("submit", { submitter: finish });
  form.fire("submit", { submitter: finish });
  assert.equal(state.posts.length, 1);
  await settle();
  assert.equal(state.hidden, 0);
  assert.equal(parts["[data-onboarding-error]"].hidden, false);
  assert.equal(finish.hasAttribute("aria-busy"), false);

  form.fire("submit", { submitter: finish });
  await settle();
  assert.equal(state.posts.length, 2);
  assert.equal(state.hidden, 1);
});

test("a stalled save times out and clears the loading state", async () => {
  let expire;
  const { form, finish, parts, state } = start({
    clock: { setTimeout: callback => { expire = callback; }, clearTimeout() {} },
    reply: ({ signal }) => new Promise((resolve, reject) => {
      signal.addEventListener("abort", () => reject(new Error("Timed out")), { once: true });
    }),
  });
  form.fire("submit", { submitter: finish });
  assert.equal(finish.getAttribute("aria-busy"), "true");
  expire();
  await settle();
  assert.equal(finish.hasAttribute("aria-busy"), false);
  assert.equal(parts["[data-onboarding-error]"].hidden, false);
  assert.equal(state.hidden, 0);
});

test("returning customers are not interrupted but can replay the tutorial", () => {
  const { modal, state } = start({ autostart: false });
  assert.equal(state.shown, 0);
  modal.fire("hidden.bs.modal");
  assert.equal(state.posts.length, 0);
});

test("missing Bootstrap leaves the plain form to submit normally", () => {
  const { form, finish, state } = start({ bootstrap: false });
  assert.equal(form.fire("submit", { submitter: finish }).defaultPrevented, undefined);
  assert.equal(state.shown, 0);
});
