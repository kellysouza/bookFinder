// The theme switch and the pixel sprites, shared by the finder and the shelf.
(() => {
  const KEY = "bookfinder-theme";
  const root = document.documentElement;

  function stored() {
    try {
      return localStorage.getItem(KEY);
    } catch {
      return null;
    }
  }

  function apply(theme) {
    root.dataset.theme = theme;
    const button = document.querySelector("#theme-toggle");
    if (button) {
      button.textContent = theme === "dark" ? "Light" : "Dark";
      button.setAttribute("aria-label", theme === "dark" ? "Switch to the light theme" : "Switch to the dark theme");
    }
  }

  apply(stored() === "light" ? "light" : "dark");

  const PALETTE = {
    H: "#4b4f86", h: "#393c68", s: "#e8d48a", T: "#c9a75a", F: "#e3bd98", E: "#2b2d42",
    N: "#c99a7a", B: "#e9e4d8", b: "#c9c2b2", R: "#5a5f9a", r: "#464a7e", W: "#7a5236",
    G: "#d9f2e6", g: "#9fd3bd", K: "#2b2d42", c: "#cfe9dc", o: "#9fd3bd", L: "#4a4b5c",
    M: "#8fbfa6", D: "#2e2f3c", d: "#4e5066", f: "#d9a066", X: "#b5643c",
  };

  const SPRITES = {
    wizard: `
      ........HH..........gg..
      .......HHh.........gGGg.
      ......HHHh.........GggG.
      ......HsHhh........gGGg.
      .....HHHHHh.........gg..
      .....HHHHHhh........WW..
      ....HHHHHHHhh.......WW..
      ..TTTTTTTTTTTTT.....WW..
      .....FFFFFFF........WW..
      .....FEFFFEF........WW..
      .....FFFNFFF........WW..
      ....BBBFFFBBB.......WW..
      ....BBBBBBBBB......FWW..
      ...RBBBBBBBBBR....RRWW..
      ..RRBBBbBBbBBRRRRRR.WW..
      ..RRRBBBBBBBRRR.....WW..
      ..RRRRBBBBBRRRR.....WW..
      ..RRRRRBBBRRRRR.....WW..
      ..RRRRRRTRRRRRr.....WW..
      ..RRRRRRTRRRRrr.....WW..
      .RRRRRRRTRRRRrr.....WW..
      .RRRRRRRTRRRRrrr....WW..
      .RRRRRRRTRRRrrrr....WW..
      RRRRRRRRTRRRrrrr....WW..
      RRRRRRRRTRRRrrrrr...WW..
      .KKK.........KKK....WW..`,
    cauldron: `
      ..LLLLLLLLLLLLLL..
      .LMMMMMMMMMMMMMML.
      .LLLLLLLLLLLLLLLL.
      ..DDDDDDDDDDDDDD..
      .DDdDDDDDDDDDDDDD.
      .DDdDDDDDDDDDDDDD.
      .DDDDDDDDDDDDDDDD.
      ..DDDDDDDDDDDDDD..
      ...DDDDDDDDDDDD...
      ...f..XfX.fXf..f..
      ..XfXXfXXXXfXXfX..`,
  };

  function drawSprite(svg, name, size) {
    const rows = SPRITES[name].trim().split("\n").map((row) => row.trim());
    svg.setAttribute("width", rows[0].length * size);
    svg.setAttribute("height", rows.length * size);
    svg.setAttribute("viewBox", `0 0 ${rows[0].length} ${rows.length}`);
    const ns = "http://www.w3.org/2000/svg";
    rows.forEach((row, y) => {
      [...row].forEach((cell, x) => {
        if (!PALETTE[cell]) {
          return;
        }
        const pixel = document.createElementNS(ns, "rect");
        pixel.setAttribute("x", x);
        pixel.setAttribute("y", y);
        pixel.setAttribute("width", 1);
        pixel.setAttribute("height", 1);
        pixel.setAttribute("fill", PALETTE[cell]);
        svg.append(pixel);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    apply(root.dataset.theme);
    const button = document.querySelector("#theme-toggle");
    if (button) {
      button.addEventListener("click", () => {
        const next = root.dataset.theme === "dark" ? "light" : "dark";
        apply(next);
        try {
          localStorage.setItem(KEY, next);
        } catch {
          // The choice lasts for this page only.
        }
      });
    }
    for (const svg of document.querySelectorAll("svg[data-sprite]")) {
      drawSprite(svg, svg.dataset.sprite, Number(svg.dataset.size || 6));
    }
  });
})();
