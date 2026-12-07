const TM_VERB = { created: "created", claimed: "assigned to you", moved: "moved", commented: "commented" };

function renderTaskChanges(rows) {
  const list = document.getElementById("tm");
  list.replaceChildren(...rows.map(r => {
    const link = el("a", { href: `https://tasks.otmops.com/tasks/${r.key}`, target: "_blank", rel: "noopener", textContent: r.key });
    const change = r.action === "moved" ? `${r.frm} → ${r.to}` : TM_VERB[r.action] || r.action;
    return el("li", {}, link, ` · ${r.title || ""} — ${change}`, r.why ? el("span", { className: "why", textContent: ` (${r.why})` }) : "");
  }));
  if (!rows.length) list.replaceChildren(el("li", { className: "empty", textContent: "No task changes today." }));
}

renderTaskChanges(TM);
