/* Pure toolbox operations, shared by the browser workspaces and regression tests. */
(function (root) {
  "use strict";
  function calculate(source) {
    const input = source.replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-").trim();
    if (!input || input.length > 300) throw new Error("Enter a calculation of up to 300 characters.");
    const tokens = [];
    let offset = 0;
    while (offset < input.length) {
      const tail = input.slice(offset);
      const match = /^(?:\s+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|[+*/^%()\-])/.exec(tail);
      if (!match) throw new Error("Use numbers, brackets and math operators only.");
      if (match[0].trim()) tokens.push(match[0]);
      offset += match[0].length;
    }
    let index = 0;
    const precedence = { "+": 1, "-": 1, "*": 2, "/": 2, "^": 4 };
    function expression(minimum) {
      const token = tokens[index++];
      let value;
      if (token === "+" || token === "-") value = (token === "-" ? -1 : 1) * expression(3);
      else if (token === "(") {
        value = expression(0);
        if (tokens[index++] !== ")") throw new Error("Check your opening and closing brackets.");
      } else if (token && /^(?:\d|\.)/.test(token)) value = Number(token);
      else throw new Error("Enter a number where an operand is expected.");
      while (index < tokens.length) {
        const operator = tokens[index];
        if (operator === "%") { value /= 100; index++; continue; }
        const priority = precedence[operator];
        if (priority === undefined || priority < minimum) break;
        index++;
        const right = expression(priority + (operator === "^" ? 0 : 1));
        if (operator === "+") value += right;
        if (operator === "-") value -= right;
        if (operator === "*") value *= right;
        if (operator === "/") { if (right === 0) throw new Error("Cannot divide by zero."); value /= right; }
        if (operator === "^") value = value ** right;
      }
      if (!Number.isFinite(value)) throw new Error("The result is outside the supported number range.");
      return value;
    }
    const result = expression(0);
    if (index !== tokens.length) throw new Error("Check the operators and brackets in your calculation.");
    return Number(result.toPrecision(14));
  }

  const units = {
    Length: { Meters: 1, Kilometers: 1000, Centimeters: .01, Millimeters: .001, Inches: .0254, Feet: .3048, Yards: .9144, Miles: 1609.344 },
    Weight: { Kilograms: 1, Grams: .001, Milligrams: .000001, "Metric tonnes": 1000, Pounds: .45359237, Ounces: .028349523125 },
    Temperature: { Celsius: 1, Fahrenheit: 1, Kelvin: 1 },
    Area: { "Square meters": 1, "Square kilometers": 1e6, Hectares: 10000, Acres: 4046.8564224, "Square feet": .09290304, "Square miles": 2589988.110336 },
    Volume: { Liters: 1, Milliliters: .001, "Cubic meters": 1000, "US gallons": 3.785411784, "US cups": .2365882365, "US fluid ounces": .0295735295625 },
    Data: { Bytes: 1, "Kilobytes (KB)": 1000, "Megabytes (MB)": 1e6, "Gigabytes (GB)": 1e9, "Kibibytes (KiB)": 1024, "Mebibytes (MiB)": 1048576, "Gibibytes (GiB)": 1073741824, Bits: .125 },
  };
  function convertUnit(value, category, from, to) {
    if (typeof value !== "number" || !Number.isFinite(value)) throw new Error("Enter a valid number.");
    if (!units[category] || !Object.hasOwn(units[category], from) || !Object.hasOwn(units[category], to)) throw new Error("Choose valid units.");
    let result;
    if (category === "Temperature") {
      const celsius = from === "Fahrenheit" ? (value - 32) * 5 / 9 : from === "Kelvin" ? value - 273.15 : value;
      if (celsius < -273.15 - 1e-9) throw new Error("Temperature cannot be below absolute zero.");
      result = to === "Fahrenheit" ? celsius * 9 / 5 + 32 : to === "Kelvin" ? celsius + 273.15 : celsius;
    } else result = value * units[category][from] / units[category][to];
    if (!Number.isFinite(result)) throw new Error("The result is outside the supported number range.");
    return Number(result.toPrecision(12));
  }

  function countText(text) {
    let words;
    if (typeof Intl.Segmenter === "function") words = [...new Intl.Segmenter(undefined, { granularity: "word" }).segment(text)].filter(item => item.isWordLike).length;
    else words = (text.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu) || []).length;
    const sentences = text.trim() ? (text.match(/[^.!?。！？]+(?:[.!?。！？]+|$)/gu) || []).filter(item => /[\p{L}\p{N}]/u.test(item)).length : 0;
    return { words, characters: [...text].length, noSpaces: [...text.replace(/\s/gu, "")].length, sentences, minutes: Math.ceil(words / 200) };
  }

  const passwordGroups = { upper: "ABCDEFGHIJKLMNOPQRSTUVWXYZ", lower: "abcdefghijklmnopqrstuvwxyz", digits: "0123456789", symbols: "!@#$%^&*()-_=+[]{};:,.?" };
  function generatePassword(length, groups, random = root.crypto) {
    if (!Number.isInteger(length) || length < 8 || length > 128) throw new Error("Choose a password length between 8 and 128.");
    const sets = groups.map(key => passwordGroups[key]).filter(Boolean);
    if (!sets.length) throw new Error("Select at least one character group.");
    if (!random || typeof random.getRandomValues !== "function") throw new Error("Secure randomness is unavailable in this browser.");
    const alphabet = sets.join("");
    function pick(maximum) {
      const threshold = Math.floor(256 / maximum) * maximum;
      const byte = new Uint8Array(1);
      do { random.getRandomValues(byte); } while (byte[0] >= threshold);
      return byte[0] % maximum;
    }
    const characters = sets.map(set => set[pick(set.length)]);
    while (characters.length < length) characters.push(alphabet[pick(alphabet.length)]);
    for (let i = characters.length - 1; i > 0; i--) { const j = pick(i + 1); [characters[i], characters[j]] = [characters[j], characters[i]]; }
    return characters.join("");
  }

  function transformText(slug, action, text) {
    if (slug === "json-formatter") return JSON.stringify(JSON.parse(text), null, action === "format" ? 2 : 0);
    if (slug === "url-encoder") return action === "encode" ? encodeURIComponent(text) : decodeURIComponent(text.replace(/\+/g, " "));
    if (slug === "base64") {
      if (action === "encode") {
        const bytes = new TextEncoder().encode(text);
        let binary = "";
        for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
        return btoa(binary);
      }
      const input = text.replace(/\s/g, "");
      if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(input)) throw new Error("Enter valid, padded Base64 text.");
      return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(atob(input), char => char.charCodeAt(0)));
    }
    throw new Error("This text operation is unavailable.");
  }
  const engine = { calculate, units, convertUnit, countText, generatePassword, transformText };
  if (typeof module !== "undefined" && module.exports) module.exports = engine;
  else root.Toolbox = engine;
})(globalThis);
