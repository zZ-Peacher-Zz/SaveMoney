import * as React from "react";
import { createRoot } from "react-dom/client";
import { vi } from "date-fns/locale";
import { Calendar } from "./calendar";
import { Button } from "./button";

const incomeButton = document.getElementById("openIncomeDialog");
if (incomeButton) {
  const mount = document.createElement("span");
  mount.className = "income-button-mount";
  incomeButton.replaceWith(mount);
  createRoot(mount).render(
    <Button id="openIncomeDialog" type="button" variant="default"
      className="button primary income-action shadcn-income-button min-h-11 rounded-xl px-3 text-base"
      aria-label="Thêm thu nhập" aria-haspopup="dialog" aria-controls="incomeDialog">
      <span className="income-action-full">Thêm thu nhập</span>
      <span className="income-action-short">Thêm thu</span>
    </Button>
  );
}

function parse(value) {
  if (!/^\d{4}-\d{2}(-\d{2})?$/.test(value)) return undefined;
  const [y, m, d = 1] = value.split("-").map(Number);
  return new Date(y, m - 1, d);
}
function iso(date, monthOnly) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}${monthOnly ? "" : `-${String(date.getDate()).padStart(2, "0")}`}`;
}
function DatePicker({input, wrapper, monthOnly}) {
  const [open, setOpen] = React.useState(false);
  const [selected, setSelected] = React.useState();
  const [month, setMonth] = React.useState(new Date());
  const [bounds, setBounds] = React.useState({});
  const popup = React.useRef();
  function choose(date) {
    input.value = iso(date, monthOnly);
    setSelected(date); setOpen(false);
    input.dispatchEvent(new Event("input", {bubbles: true}));
    input.dispatchEvent(new Event("change", {bubbles: true}));
    input.focus({preventScroll: true});
  }
  React.useEffect(() => {
    const show = () => {
      const date = parse(input.value);
      setSelected(date);
      setMonth(date || parse(input.min) || new Date());
      setBounds({min: parse(input.min), max: parse(input.max)});
      setOpen(true);
    };
    const keyboard = e => {
      if (["ArrowDown", "Enter", " "].includes(e.key)) { e.preventDefault(); show(); }
      if (e.key === "Escape" && input.getAttribute("aria-expanded") === "true") {
        e.preventDefault(); e.stopPropagation(); setOpen(false);
      }
    };
    const outside = e => { if (!wrapper.contains(e.target)) setOpen(false); };
    const close = () => setOpen(false);
    const form = input.form;
    const dialog = input.closest("dialog");
    input.addEventListener("click", show);
    input.addEventListener("keydown", keyboard);
    document.addEventListener("pointerdown", outside);
    form?.addEventListener("reset", close);
    dialog?.addEventListener("close", close);
    return () => {
      input.removeEventListener("click", show);
      input.removeEventListener("keydown", keyboard);
      document.removeEventListener("pointerdown", outside);
      form?.removeEventListener("reset", close);
      dialog?.removeEventListener("close", close);
    };
  }, []);
  React.useLayoutEffect(() => {
    input.setAttribute("aria-expanded", String(open));
    if (!open || !popup.current) return;
    const node = popup.current;
    node.showPopover?.();
    const position = () => {
      const anchor = input.getBoundingClientRect();
      const viewport = window.visualViewport;
      const left = viewport?.offsetLeft || 0, top = viewport?.offsetTop || 0;
      const width = viewport?.width || innerWidth, height = viewport?.height || innerHeight;
      node.style.maxHeight = `${Math.max(100, height - 24)}px`;
      const rect = node.getBoundingClientRect();
      const below = anchor.bottom + 8;
      const y = below + rect.height <= top + height - 12 ? below : anchor.top - rect.height - 8;
      node.style.left = `${Math.max(left + 12, Math.min(anchor.left, left + width - rect.width - 12))}px`;
      node.style.top = `${Math.max(top + 12, Math.min(y, top + height - rect.height - 12))}px`;
    };
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    window.visualViewport?.addEventListener("resize", position);
    return () => {
      node.hidePopover?.();
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
      window.visualViewport?.removeEventListener("resize", position);
    };
  }, [open, month]);
  if (!open) return null;
  return <div ref={popup} popover="manual" id={`${input.id}Calendar`} className="shadcn-date-popover" role="dialog" aria-label={monthOnly ? "Chọn tháng" : "Chọn ngày"}
    onKeyDown={e => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setOpen(false); input.focus(); } }}>
    {monthOnly ? <div className="month-calendar">
      <div className="month-calendar-heading">
        <button type="button" aria-label="Năm trước" disabled={month.getFullYear() <= 1970} onClick={() => setMonth(new Date(month.getFullYear()-1, 0, 1))}>‹</button>
        <select aria-label="Chọn năm" value={month.getFullYear()} onChange={e => setMonth(new Date(Number(e.target.value), 0, 1))}>
          {Array.from({length: 131}, (_, i) => 1970+i).map(y => <option key={y} value={y}>{y}</option>)}
        </select>
        <button type="button" aria-label="Năm sau" disabled={month.getFullYear() >= 2100} onClick={() => setMonth(new Date(month.getFullYear()+1, 0, 1))}>›</button>
      </div>
      <div className="month-calendar-grid" role="group" aria-label={`Các tháng năm ${month.getFullYear()}`}>
        {Array.from({length: 12}, (_, m) => <button key={m} type="button" aria-label={`Tháng ${m+1} năm ${month.getFullYear()}`}
          aria-pressed={selected?.getFullYear() === month.getFullYear() && selected?.getMonth() === m}
          onClick={() => choose(new Date(month.getFullYear(), m, 1))}>Tháng {m+1}</button>)}
      </div>
    </div> : <Calendar mode="single" locale={vi} selected={selected} month={month} onMonthChange={setMonth}
      formatters={{formatMonthDropdown: date => date.toLocaleDateString("vi-VN", {month: "short"})}}
      captionLayout="dropdown" startMonth={new Date(1970, 0)} endMonth={new Date(2100, 11)}
      disabled={[...(bounds.min ? [{before: bounds.min}] : []), ...(bounds.max ? [{after: bounds.max}] : [])]}
      autoFocus onSelect={date => {
        if (!date) return;
        choose(date);
      }} />}
    <button type="button" className="shadcn-calendar-close" onClick={() => {setOpen(false);input.focus();}}>Đóng lịch</button>
  </div>;
}
for (const id of ["monthPicker", "dateInput", "historyFrom", "historyTo", "savingsGoalMonth", "incomeDate", "comparisonMonth", "openingBalanceMonth"]) {
  const input = document.getElementById(id);
  if (!input) continue;
  const value = input.value;
  input.type = "text";
  input.value = value;
  input.readOnly = true;
  input.setAttribute("aria-haspopup", "dialog");
  input.setAttribute("aria-controls", `${id}Calendar`);
  input.setAttribute("aria-expanded", "false");
  input.classList.add("shadcn-date-input");
  const wrapper = document.createElement("span");
  wrapper.className = "shadcn-date-field";
  input.before(wrapper);wrapper.append(input);
  const mount = document.createElement("span");wrapper.append(mount);
  createRoot(mount).render(<DatePicker input={input} wrapper={wrapper} monthOnly={["monthPicker", "savingsGoalMonth", "comparisonMonth", "openingBalanceMonth"].includes(id)} />);
}
