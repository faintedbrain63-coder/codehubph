const assert = require("node:assert/strict");
const { test } = require("node:test");
const { webcrypto } = require("node:crypto");
const toolbox = require("../static/js/tools-engine.js");

test("calculator handles precedence, brackets, percentages and scientific notation", () => {
  for (const [input, result] of [["2 + 3 * 4", 14], ["(2 + 3) × 4", 20], ["2^3^2", 512], ["-2^2", -4], ["2^-2", .25], ["200 * 15%", 30], ["0.1 + 0.2", .3], ["1e3 / 4", 250]]) {
    assert.equal(toolbox.calculate(input), result, input);
  }
});
test("calculator rejects executable input, incomplete expressions and non-finite results", () => {
  for (const input of ["alert(1)", "1/0", "(1+2", "1 2", "3+", "2(3)", "9^999", "1e309", ""]) assert.throws(() => toolbox.calculate(input), input);
});
test("unit conversion handles exact factors, temperatures and decimal/binary data", () => {
  assert.equal(toolbox.convertUnit(1, "Length", "Inches", "Centimeters"), 2.54);
  assert.equal(toolbox.convertUnit(32, "Temperature", "Fahrenheit", "Celsius"), 0);
  assert.equal(toolbox.convertUnit(0, "Temperature", "Celsius", "Kelvin"), 273.15);
  assert.equal(toolbox.convertUnit(1, "Data", "Kibibytes (KiB)", "Bytes"), 1024);
  assert.equal(toolbox.convertUnit(1, "Data", "Kilobytes (KB)", "Bytes"), 1000);
  assert.throws(() => toolbox.convertUnit(-1, "Temperature", "Kelvin", "Celsius"));
  assert.throws(() => toolbox.convertUnit(Infinity, "Length", "Meters", "Feet"));
});
test("word counts handle Unicode and empty content", () => {
  assert.deepEqual(toolbox.countText(""), { words: 0, characters: 0, noSpaces: 0, sentences: 0, minutes: 0 });
  const counts = toolbox.countText("Hello world! Another sentence.");
  assert.equal(counts.words, 4); assert.equal(counts.sentences, 2); assert.equal(counts.minutes, 1);
  assert.equal(toolbox.countText("👋").characters, 1);
  assert.equal(toolbox.countText("你好世界").words > 0, true);
});
test("JSON validation formats, minifies and rejects invalid data", () => {
  assert.equal(toolbox.transformText("json-formatter", "format", '{"a":1}'), '{\n  "a": 1\n}');
  assert.equal(toolbox.transformText("json-formatter", "minify", '{ "a": 1 }'), '{"a":1}');
  assert.throws(() => toolbox.transformText("json-formatter", "format", '{"a":}'));
});
test("Base64 round trips Unicode and rejects malformed or binary data", () => {
  const text = "Kumusta, 世界! 👋";
  const encoded = toolbox.transformText("base64", "encode", text);
  assert.equal(toolbox.transformText("base64", "decode", encoded), text);
  assert.throws(() => toolbox.transformText("base64", "decode", "%%%"));
  assert.throws(() => toolbox.transformText("base64", "decode", "/w=="));
});
test("URL components round trip and form plus signs decode as spaces", () => {
  const text = "hello & 世界/👋";
  assert.equal(toolbox.transformText("url-encoder", "decode", toolbox.transformText("url-encoder", "encode", text)), text);
  assert.equal(toolbox.transformText("url-encoder", "decode", "hello+world%2B"), "hello world+");
  assert.throws(() => toolbox.transformText("url-encoder", "decode", "%ZZ"));
});
test("passwords contain every selected group at the requested length", () => {
  for (let i = 0; i < 20; i++) {
    const value = toolbox.generatePassword(24, ["upper", "lower", "digits", "symbols"], webcrypto);
    assert.equal(value.length, 24);
    assert.match(value, /[A-Z]/); assert.match(value, /[a-z]/); assert.match(value, /[0-9]/); assert.match(value, /[^a-zA-Z0-9]/);
  }
  assert.match(toolbox.generatePassword(12, ["digits"], webcrypto), /^[0-9]{12}$/);
  assert.throws(() => toolbox.generatePassword(12, [], webcrypto));
  assert.throws(() => toolbox.generatePassword(7, ["upper"], webcrypto));
  assert.throws(() => toolbox.generatePassword(12, ["upper"], {}));
});
