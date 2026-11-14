// Paste the whole function into the browser tool's evaluate call
// (Playwright MCP: browser_evaluate { function: "<this file>" }).
// Returns computed layout + style values for every visible element of the
// CURRENT UI state, so design tokens and spacing come from the browser, not guesses.
// Save the returned JSON to HTML_Analysis/DesignSpecification/measurements/<Screen>__<state>.json
() => {
  const px = (v) => (v && v.endsWith('px') ? Math.round(parseFloat(v) * 100) / 100 : v);
  const sides = (cs, p) => [cs[p + 'Top'], cs[p + 'Right'], cs[p + 'Bottom'], cs[p + 'Left']].map(px);
  const visible = (el, cs) => {
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const selectorOf = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 5) {
      let part = node.tagName.toLowerCase();
      if (node.id) { parts.unshift('#' + CSS.escape(node.id)); break; }
      const cls = [...node.classList].slice(0, 2).map((c) => '.' + CSS.escape(c)).join('');
      part += cls;
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter((c) => c.tagName === node.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(' > ');
  };
  const ownText = (el) => [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join(' ').trim();
  const sx = window.scrollX, sy = window.scrollY;
  const out = [];
  const scrollContainers = [];
  const fixed = [];
  const SKIP = new Set(['SCRIPT', 'STYLE', 'META', 'LINK', 'HEAD', 'TITLE', 'NOSCRIPT', 'BR']);
  for (const el of document.querySelectorAll('body *')) {
    if (SKIP.has(el.tagName)) continue;
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue; // treat svg as one asset
    const cs = getComputedStyle(el);
    if (!visible(el, cs)) continue;
    const r = el.getBoundingClientRect();
    const text = ownText(el);
    const isMedia = ['IMG', 'SVG', 'svg', 'VIDEO', 'CANVAS', 'PICTURE'].includes(el.tagName);
    const hasBox = cs.backgroundColor !== 'rgba(0, 0, 0, 0)' || cs.backgroundImage !== 'none' || cs.borderStyle !== 'none' ||
      cs.boxShadow !== 'none' || parseFloat(cs.borderRadius) > 0;
    const interactive = el.matches('button, a, input, select, textarea, [onclick], [role=button], [tabindex], label') || cs.cursor === 'pointer';
    const overflowY = cs.overflowY, overflowX = cs.overflowX;
    if ((['auto', 'scroll'].includes(overflowY) && el.scrollHeight > el.clientHeight + 1) ||
        (['auto', 'scroll'].includes(overflowX) && el.scrollWidth > el.clientWidth + 1)) {
      scrollContainers.push({ selector: selectorOf(el), axis: el.scrollWidth > el.clientWidth + 1 ? (el.scrollHeight > el.clientHeight + 1 ? 'both' : 'horizontal') : 'vertical',
        client: [el.clientWidth, el.clientHeight], content: [el.scrollWidth, el.scrollHeight] });
    }
    if (cs.position === 'fixed' || cs.position === 'sticky') {
      fixed.push({ selector: selectorOf(el), position: cs.position, top: px(cs.top), bottom: px(cs.bottom), height: Math.round(r.height), zIndex: cs.zIndex });
    }
    if (!text && !isMedia && !hasBox && !interactive) continue; // pure layout wrappers: skip
    const item = {
      selector: selectorOf(el),
      tag: el.tagName.toLowerCase(),
      text: text ? text.slice(0, 80) : undefined,
      frame: { x: Math.round((r.left + sx) * 10) / 10, y: Math.round((r.top + sy) * 10) / 10, w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10 },
      display: cs.display,
      position: cs.position !== 'static' ? cs.position : undefined,
      padding: sides(cs, 'padding'),
      margin: sides(cs, 'margin'),
      gap: cs.gap !== 'normal' ? cs.gap : undefined,
      flex: cs.display.includes('flex') ? { direction: cs.flexDirection, justify: cs.justifyContent, align: cs.alignItems } : undefined,
      background: cs.backgroundColor !== 'rgba(0, 0, 0, 0)' ? cs.backgroundColor : undefined,
      backgroundImage: cs.backgroundImage !== 'none' ? cs.backgroundImage : undefined,
      radius: cs.borderRadius !== '0px' ? cs.borderRadius : undefined,
      border: cs.borderStyle !== 'none' ? `${cs.borderTopWidth} ${cs.borderTopStyle} ${cs.borderTopColor}` : undefined,
      shadow: cs.boxShadow !== 'none' ? cs.boxShadow : undefined,
      opacity: cs.opacity !== '1' ? cs.opacity : undefined,
      interactive: interactive || undefined,
    };
    if (text || ['INPUT', 'TEXTAREA', 'BUTTON', 'SELECT'].includes(el.tagName)) {
      Object.assign(item, {
        color: cs.color, fontFamily: cs.fontFamily, fontSize: px(cs.fontSize), fontWeight: cs.fontWeight,
        lineHeight: px(cs.lineHeight), letterSpacing: cs.letterSpacing !== 'normal' ? cs.letterSpacing : undefined,
        textAlign: cs.textAlign, textTransform: cs.textTransform !== 'none' ? cs.textTransform : undefined,
      });
    }
    if (el.tagName === 'IMG') Object.assign(item, { src: el.currentSrc || el.src, natural: [el.naturalWidth, el.naturalHeight], objectFit: cs.objectFit, alt: el.alt });
    if (el.tagName.toLowerCase() === 'svg') Object.assign(item, { viewBox: el.getAttribute('viewBox'), svgId: el.id || undefined, fill: el.getAttribute('fill') || undefined });
    if (['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)) Object.assign(item, { inputType: el.type, placeholder: el.placeholder, name: el.name || undefined, required: el.required || undefined, pattern: el.pattern || undefined, maxLength: el.maxLength > 0 ? el.maxLength : undefined });
    out.push(item);
  }
  const fonts = [...document.fonts].filter((f) => f.status === 'loaded').map((f) => `${f.family} ${f.weight} ${f.style}`);
  return {
    url: location.href,
    viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
    document: { scrollWidth: document.documentElement.scrollWidth, scrollHeight: document.documentElement.scrollHeight, scrollY: sy },
    bodyBackground: getComputedStyle(document.body).backgroundColor,
    loadedFonts: [...new Set(fonts)],
    fixedAndSticky: fixed,
    scrollContainers,
    elements: out,
  };
}
