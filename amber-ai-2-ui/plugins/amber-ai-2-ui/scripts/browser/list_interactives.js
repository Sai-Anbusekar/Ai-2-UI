// Paste the whole function into the browser tool's evaluate call.
// Lists every interactive element in the CURRENT UI state (visible or not),
// so no button, link, tab, toggle or field is skipped during exploration.
// Keep the result as the click checklist for this state; tick each item off in
// HTML_Analysis/NavigationFlow/interaction_log.md after you have clicked it.
() => {
  const selectorOf = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 5) {
      if (node.id) { parts.unshift('#' + CSS.escape(node.id)); break; }
      let part = node.tagName.toLowerCase() + [...node.classList].slice(0, 2).map((c) => '.' + CSS.escape(c)).join('');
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
  const isVisible = (el) => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) return false;
    for (let p = el.parentElement; p; p = p.parentElement) {
      const pcs = getComputedStyle(p);
      if (pcs.display === 'none' || pcs.visibility === 'hidden') return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const container = (el) => {
    const c = el.closest('[id*=screen i],[class*=screen i],[id*=page i],[class*=page i],[class*=modal i],[class*=sheet i],[class*=dialog i],[role=dialog],[data-screen],section');
    return c ? selectorOf(c) : 'body';
  };
  const candidates = new Set(document.querySelectorAll(
    'button, a[href], input, select, textarea, label[for], summary, [onclick], [role=button], [role=tab], [role=switch], [role=checkbox], [role=radio], [role=link], [role=menuitem], [tabindex]:not([tabindex="-1"]), [data-action], [data-target], [data-toggle]'));
  for (const el of document.querySelectorAll('body *')) {
    if (getComputedStyle(el).cursor === 'pointer' && !el.closest('button, a')) candidates.add(el);
  }
  const items = [];
  for (const el of candidates) {
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
    const r = el.getBoundingClientRect();
    items.push({
      selector: selectorOf(el),
      tag: el.tagName.toLowerCase(),
      type: el.type || el.getAttribute('role') || undefined,
      label: (el.getAttribute('aria-label') || el.innerText || el.value || el.placeholder || el.title || el.alt || '').trim().replace(/\s+/g, ' ').slice(0, 60),
      handler: el.getAttribute('onclick') || el.getAttribute('href') || el.getAttribute('data-target') || el.getAttribute('data-action') || undefined,
      visible: isVisible(el),
      inViewport: r.top < innerHeight && r.bottom > 0,
      disabled: el.disabled || el.getAttribute('aria-disabled') === 'true' || undefined,
      container: container(el),
    });
  }
  return {
    url: location.href,
    visibleCount: items.filter((i) => i.visible).length,
    hiddenCount: items.filter((i) => !i.visible).length,
    note: 'Hidden items belong to other screens/states; reach them through the UI, then rerun this script.',
    items: items.sort((a, b) => Number(b.visible) - Number(a.visible)),
  };
}
