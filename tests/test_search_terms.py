"""Unit tests for Bangla/Bengali/বাংলা search term equivalence in site/common.js."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMON_JS = ROOT / "site" / "common.js"

NODE_SCRIPT = r"""
const fs = require("fs");
const vm = require("vm");
const noop = () => {};
const el = () => ({
  setAttribute: noop, addEventListener: noop, append: noop, classList: { add: noop },
  parentElement: { scrollLeft: 0, offsetLeft: 0 }, offsetLeft: 0, textContent: "", hidden: true,
});
const ctx = {
  window: {},
  document: {
    currentScript: { src: "https://awesomebanglanlp.org/common.js?v=test" },
    documentElement: { dataset: {} },
    getElementById: () => el(),
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: noop,
    createElement: () => el(),
  },
  location: { hostname: "localhost" },
  matchMedia: () => ({ matches: false, addEventListener: noop }),
  fetch: () => Promise.resolve({ ok: false }),
  localStorage: { getItem: () => null, setItem: noop },
  URL, Blob, Promise, setTimeout, clearTimeout,
};
ctx.window = ctx;
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), ctx);
const ABN = ctx.window.ABN;
console.log(JSON.stringify({
  bangla: ABN.parseTerms("Bangla sentiment"),
  bengali: ABN.parseTerms("Bengali"),
  script: ABN.parseTerms("বাংলা OCR"),
  quoted: ABN.parseTerms('"Bangla" sentiment'),
  phrase: ABN.parseTerms('"Bangla NER"'),
  other: ABN.parseTerms("Sylheti ASR"),
  customFold: ABN.parseTerms("Łukasz", (s) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase()),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TestSearchTerms(unittest.TestCase):
    def test_bangla_bengali_script_equivalence_and_quoted_exactness(self):
        out = subprocess.check_output(
            ["node", "-e", NODE_SCRIPT, str(COMMON_JS)],
            text=True,
            encoding="utf-8",
        )
        res = json.loads(out)
        expected = ["bangla", "bengali", "বাংলা"]
        self.assertEqual(res["bangla"][0]["forms"], expected)
        self.assertEqual(res["bangla"][1]["forms"], ["sentiment"])
        self.assertEqual(res["bengali"][0]["forms"], expected)
        self.assertEqual(res["script"][0]["forms"], expected)
        self.assertEqual(res["script"][1]["forms"], ["ocr"])
        self.assertEqual(res["quoted"][0]["forms"], ["bangla"])
        self.assertTrue(res["quoted"][0]["exact"])
        self.assertEqual(res["phrase"][0]["forms"], ["bangla ner"])
        self.assertEqual([t["forms"] for t in res["other"]], [["sylheti"], ["asr"]])
        self.assertEqual(res["customFold"][0]["forms"], ["łukasz"])


if __name__ == "__main__":
    unittest.main()
