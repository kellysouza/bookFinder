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

  // The guide on the finder: the wizard by default, or the librarian.
  const GUIDE_KEY = "bookfinder-guide";
  function storedGuide() {
    try {
      return localStorage.getItem(GUIDE_KEY);
    } catch {
      return null;
    }
  }
  root.dataset.guide = storedGuide() === "librarian" ? "librarian" : "wizard";
  window.setGuide = (guide) => {
    root.dataset.guide = guide;
    try {
      localStorage.setItem(GUIDE_KEY, guide);
    } catch {
      // The choice lasts for this page only.
    }
  };

  const PALETTE = {
    H: "#4b4f86", h: "#393c68", s: "#e8d48a", T: "#c9a75a", F: "#e3bd98", E: "#2b2d42",
    N: "#c99a7a", B: "#e9e4d8", b: "#c9c2b2", R: "#5a5f9a", r: "#464a7e", W: "#7a5236",
    G: "#d9f2e6", g: "#9fd3bd", K: "#2b2d42", c: "#cfe9dc", o: "#9fd3bd", L: "#4a4b5c",
    M: "#8fbfa6", D: "#2e2f3c", d: "#4e5066", f: "#d9a066", X: "#b5643c",
    A: "#d6d2ca", a: "#a9a59e", O: "#8a6a4a", C: "#9a6f7a", k: "#7d5862", S: "#ece6d6",
    Y: "#5d74a3", y: "#f3ead2", l: "#5f8f6f", U: "#f2e3a0", J: "#7a5236", j: "#5a3d26",
    V: "#a3705f", v: "#8a5a4c", Z: "#b39a62",
    1: "#ffffff", 2: "#e8a890", 3: "#9a5a5a", I: "#b0606a", u: "#7fb7b0", e: "#5f7f5a", n: "#4f6b4b", q: "#d6d2ca", Q: "#a9a59e", w: "#6f6390", p: "#b39a72", P: "#8f7656",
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
    librarian: `
      ................................................
      ................................................
      ................................................
      ................................................
      ................................................
      ...................AAAAAAAAAA...................
      .................AAAAAAAAAAAAAA.................
      ................AAAAAAAAAAAAAAAA................
      ...............AAAAAAAAAAAaaaaaaA...............
      ..............AAAAAAAAAAAAaaaaaaAA..............
      ..............AAAAAAAFFFFFFAAAAAAA..............
      .............AAAAAFFFFFFFFFFFFAAAAA.............
      .............AAAAFFFFFFFFFFFFFFAAAA.............
      .............AAAAFFFFFFFFFFFFFFAAAA.............
      .............AAAFFOOOOFFFFOOOOFFAAA.............
      ............AAAAFOFFFFOFFOFFFFOFAAAA............
      .............AAAOFFFFFFOOFFFFFFOAAA.............
      .............AAOOFFE1FFOOFFE1FFOAOA.............
      .............AATOFFEEFFOOFFEEFFOAuA.............
      .............AAAOFFFFFFOOFFFFFFOAAA.............
      ..............AIFO2FFFOFNOFFF2OFAT..............
      ..............AAF2OOOOFFNFOOOO2FAA..............
      ...............TAF2FFFFFFFFFF2FAAI..............
      ................AFFFFFFFFFFFFFFA................
      ................uAFFF3FFFF3FFFA.T...............
      ...................FFF3333FFF...................
      .................T..FFFFFFFF...u................
      .....................FFFFFF.....................
      ..................I..FFFFFF...T.................
      ................CCCSSFFFFFFSSCC.................
      ...............CCCCTSSSSSSSSCICC................
      ..............CCCCCCSSSSSSSSCCCCC...............
      .............CCCCCCCCSSSSSSCCCCCCC..............
      ............CCCCCCCCCSSSSSSCCCCCCCC.............
      ............CCCCCCCCCSSSSSCCCCCCCCCC............
      ............CCCCCCCCCCSSSSCCCCCCCCCC............
      ............CCCCCCCCCCSSSSCCCCCCCCCC............
      ............CYYYYYYYYYYZZYYYYYYYYYYC............
      .........CCCCYyyyyyyyyyZZyyyyyyyyyYCCCC.........
      .........CCCCYyqqqqqqqyZZyqqqqqqqyYCCCC.........
      .........CFFFFyyyyyyyyyZZyyyyyyyyyFFFFC.........
      .........CFFFFyqqqqqqqyZZyqqqqqqqyFFFFC.........
      ..........FFFFYYYYYYYYYZZYYYYYYYYYFFFF..........
      ...........CCYYYYYYYYYYZZYYYYYYYYYYCC...........
      ...........CCCCCCCCCCCCCCCCCCCCCCCCCC...........
      ...........CkkCCCCCCCCCCCCCCCCCCCCkkC...........
      ...........CkkCCCCCCCCCCCCCCCCCCCCkkC...........
      ..........CCkkCCCCCCCCCCCCCCCCCCCCkkC...........
      ..........CCkkCCCCCCCCCCCCCCCCCCCCkkCC..........
      ..........CCkkCCCCCCCCCCCCCCCCCCCCkkCC..........
      ..........CCkkCKKKKKCCCCCCCCKKKKKCkkCC..........
      ..........CCkkCKKKKKCCCCCCCCKKKKKCkkCC..........`,
    desk: `
      ...............ll.......
      ..............llll......
      .............llllll.....
      ..............UUUU......
      ...YYYYY.......TT.......
      ...yyyyy.......TT.......
      ..VVVVVVV......TT.......
      ..vvvvvvv.....TTTT......
      .ZZZZZZZZZ..............
      JJJJJJJJJJJJJJJJJJJJJJJJ
      jJJJJJJJJJJJJJJJJJJJJJJj
      .jj..................jj.
      .jj..................jj.
      .jj..................jj.`,
    lawn: `
      eeeeenPppPneeeeeeeeeeeeeeneeenPppPeeeeee
      eeeeeeePppPeeeeeeeeeeeeeeeeeePppPeeeeeee
      eneeeeeePppPeeeneneeeeeeenenPppPeeeeneee
      eeeeeeeeePppPeeeeeeeeneeneePppPneeeeeenn
      eeeeeeeeeePppPeeeneeeeeeeePppPeeeeeeeeee
      eeeeeeeeeeeePppPeeeeeeeePppPeeeeneeeeeee
      eeeeeeeneeenePppPeeeeenPppPeeeeeeeeeeeee
      eeeeeeeeeneenePppPeeeePppPenneeneeeeeeee
      eeeeeeeeneeeeeeePppppppPeeeeeeeeeeneeeee
      eeeeeeeeeeeeeeneePppppPneeeeneeeeeeeenee
      eeeeneeeeeeeeeeeeePppPeeeeeeeeeeeeeeeeee
      eeeeeeeeeeeeeeeeenPppPeeeeeeeeeeeeeeeeee
      eeeeeeeeeeeeeeeeeePppPeeeeeeeeeeneeeeeee
      eeeeeeeeeeeeeeeeeePppPeeeeeeeeeeeeeeeeee
      eeeeeeeeneeeeeeeenPppPeeeeeeeeeeeeeeeeee
      eeeeeeeeeeeeeneeeePppPeeeeeeeeeeneeeeeee
      neeeeeeeeeneeneeeePppPeeeeeeeeeeeeeeenne
      eeeeeeeeeeeeeeeeeePppPneeeeeeeeeneeennee`,
    library: `
      ..........qq..........
      ........qqqqqq........
      ......qqqqUUqqqq......
      ....qqqqqqqqqqqqqq....
      ..QQQQQQQQQQQQQQQQQQ..
      ...qqDqqDDDDDDqqDqq...
      ...qqDqqDDDDDDqqDqq...
      ...qqDqqDDJJDDqqDqq...
      ...qqDqqDDJJDDqqDqq...
      ...qqDqqDDJJDDqqDqq...
      ...qqDqqDDJJDDqqDqq...
      ...qqDqqDDJJDDqqDqq...
      ..QQQQQQQQQQQQQQQQQQ..
      .qqqqqqqqqqqqqqqqqqqq.
      QQQQQQQQQQQQQQQQQQQQQQ`,
    bookshop: `
      .........ss.........
      ........HHHH........
      .......HHHHHH.......
      ......HHHHhHHH......
      .....HHHHHHhHHH.....
      ....HHHHHHHHHhHH....
      ...HHHHHHHHHHHhHH...
      ..HHHHHHHHHHHHHHHH..
      ....wwwwwwwwwwww....
      ....wUUwwwwwwUUw....
      ....wUUwwwwwwUUw....
      ....wwwwwwwwwwww....
      ....wwwwJJJJwwww....
      ....wwwwJJJJwwww....
      ....wwwwJJsJwwww....
      ....wwwwJJJJwwww....`,
  };

  function drawSprite(svg, name, size) {
    const rows = SPRITES[name].trim().split("\n").map((row) => row.trim());
    const width = Math.max(...rows.map((row) => row.length));
    svg.setAttribute("width", width * size);
    svg.setAttribute("height", rows.length * size);
    svg.setAttribute("viewBox", `0 0 ${width} ${rows.length}`);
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

  // A library room drawn in pixels: bookcases on both sides, an arch of shelves in the
  // middle, a plank floor and a rug. A fixed seed keeps the same books on every visit.
  const BOOK_COLORS = ["#7a3b34", "#3d4f6b", "#4f6b4b", "#8a6a3a", "#6b4a5a", "#a88560", "#2f4a4a", "#8c7ca3"];
  const ROOM = { width: 140, height: 72, floor: 56 };

  function drawBackdrop(svg) {
    const ns = "http://www.w3.org/2000/svg";
    let seed = 7;
    const random = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const rect = (x, y, w, h, fill, opacity) => {
      const node = document.createElementNS(ns, "rect");
      node.setAttribute("x", x);
      node.setAttribute("y", y);
      node.setAttribute("width", w);
      node.setAttribute("height", h);
      node.setAttribute("fill", fill);
      if (opacity) {
        node.setAttribute("opacity", opacity);
      }
      svg.append(node);
    };
    svg.setAttribute("viewBox", `0 0 ${ROOM.width} ${ROOM.height}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMax slice");
    rect(0, 0, ROOM.width, ROOM.height, "#2e2118");

    function shelves(x0, x1, top, bottom, dim) {
      rect(x0, top, x1 - x0, bottom - top, "#241810");
      for (let y = top; y < bottom - 2; y += 11) {
        let x = x0 + 1;
        while (x < x1 - 1) {
          const width = 1 + Math.floor(random() * 3);
          const height = 6 + Math.floor(random() * 4);
          if (random() < 0.08) {
            x += 2;
            continue;
          }
          const w = Math.min(width, x1 - 1 - x);
          rect(x, y + 10 - height, w, height, BOOK_COLORS[Math.floor(random() * BOOK_COLORS.length)], dim);
          if (height > 7) {
            rect(x, y + 11 - height, w, 1, "#e9dcb8", 0.25 * (dim || 1));
          }
          x += w;
        }
        rect(x0, y + 10, x1 - x0, 1, "#7a5236", dim);
      }
      rect(x0 - 2, top - 2, 2, bottom - top + 2, "#6b4a2f");
      rect(x1, top - 2, 2, bottom - top + 2, "#6b4a2f");
      rect(x0 - 2, top - 2, x1 - x0 + 4, 2, "#6b4a2f");
    }

    shelves(2, 38, 2, ROOM.floor, null);
    shelves(102, 138, 2, ROOM.floor, null);
    // The arch in the middle, with dimmer shelves further back.
    rect(42, 14, 56, ROOM.floor - 14, "#1f150e");
    shelves(50, 90, 18, ROOM.floor, 0.55);
    for (let y = 0; y < 14; y += 1) {
      const half = Math.round(Math.sqrt(Math.max(0, 28 * 28 - (14 - y) * (14 - y) * 4)));
      rect(70 - half, y + 2, half * 2, 1, "#1f150e");
    }
    for (let y = 0; y < 16; y += 1) {
      const half = Math.round(Math.sqrt(Math.max(0, 30 * 30 - (16 - y) * (16 - y) * 3.4)));
      rect(70 - half, y, 3, 1, "#8a6a4a");
      rect(70 + half - 3, y, 3, 1, "#8a6a4a");
    }
    rect(40, 14, 3, ROOM.floor - 14, "#8a6a4a");
    rect(97, 14, 3, ROOM.floor - 14, "#8a6a4a");
    // Floor planks and a rug.
    for (let y = ROOM.floor; y < ROOM.height; y += 2) {
      rect(0, y, ROOM.width, 2, y % 4 === 0 ? "#6b4a2f" : "#5f4129");
    }
    for (let y = ROOM.floor + 3; y < ROOM.height; y += 1) {
      const spread = (y - ROOM.floor) * 1.6;
      rect(46 - spread, y, 48 + spread * 2, 1, "#3f5a45");
      rect(46 - spread, y, 2, 1, "#5f7f5a");
      rect(92 + spread, y, 2, 1, "#5f7f5a");
    }
    // Floating glyphs, like the dust of old spells.
    for (const [x, y] of [[30, 20], [62, 10], [84, 30], [112, 16], [24, 44]]) {
      const glyph = document.createElementNS(ns, "rect");
      glyph.setAttribute("class", "glyph");
      glyph.setAttribute("x", x);
      glyph.setAttribute("y", y);
      glyph.setAttribute("width", 2);
      glyph.setAttribute("height", 2);
      svg.append(glyph);
    }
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
    for (const svg of document.querySelectorAll("svg[data-backdrop]")) {
      drawBackdrop(svg);
    }
    for (const svg of document.querySelectorAll("svg[data-sprite]")) {
      drawSprite(svg, svg.dataset.sprite, Number(svg.dataset.size || 6));
    }
  });
})();
