//! The info panel, ours (HUD.md, "The info panel"): what the selection is, drawn in
//! the player's theme at the bottom centre of the screen, laid out by its content.
//!
//! The stock `ShipDisplay` keeps running; ours asks it which face the selection needs
//! (`engine::info::face`) and reads each part through the stock panel's own child
//! components, so the words, numbers and colours are stock's. Its faces:
//!
//! - **one object** (`Single`): the wireframe (the game's art, each system's part
//!   coloured by its damage, yellow blinking while it is repaired), the name, the class
//!   and the race emblem; for a craft the hull bar and the shields, crew, officers and
//!   special energy, cargo or construction, and its five systems with their repair
//!   state; for a planet its population, owner and metal; for a moon or a nebula its
//!   resource. A click on it takes the camera there, as stock's does.
//! - **a builder** (`Builder`): the same, and its queue of ten, the first with its
//!   progress; a click on a queued item cancels it.
//! - **a group** (`Group`): an icon per selected unit with its hull; a click selects
//!   that one alone, Shift-click takes it out of the selection.
//!
//! The craft under the pointer in the 3D view gets a small card above the panel, as
//! stock's hover strip shows it. Every part has stock's tooltip.
use crate::engine::api::info::{self, BarKind, Face, Single, Text};
use crate::engine::api::{closeup, hud, sprite};
use crate::gfx::{fade, mix, Color, Corners, Weight, R};
use crate::widgets::{theme, Align, State, Ui};
use alloc::string::String;
use alloc::vec::Vec;

/// The panel's rectangle in the last frame it drew, and when (the bar is placed
/// against it).
static mut RECT: Option<(R, f64)> = None;

/// The rectangle the panel drew in, while it is drawing.
pub fn rect() -> Option<R> {
    unsafe {
        match RECT {
            Some((r, at)) if crate::rt::now() - at < 0.5 => Some(r),
            _ => None,
        }
    }
}

struct Hover {
    /// What the pointer is over: a component of stock's whose tooltip to show, or a
    /// unit (for a group icon) whose name to show.
    key: usize,
    since: f64,
    tip: Option<(bool, f64, String)>,
}

static mut HOVER: Hover = Hover { key: 0, since: 0.0, tip: None };
static mut LAST_LOG: String = String::new();

fn hv() -> &'static mut Hover {
    unsafe { &mut *core::ptr::addr_of_mut!(HOVER) }
}

/// What a frame's layout found under the pointer, for the tooltip.
#[derive(Clone, Copy)]
pub(super) enum Tip {
    None,
    /// A stock component (its tooltip).
    Comp(usize, R),
    /// A unit in the group: its name and class.
    Unit(usize, R),
}

/// This frame's bottom row (`hud::bottom_row`), taken at the HUD's own scale before
/// the panel's, and the HUD's margin in pixels.
static mut ROW: (f32, f32, Option<(f32, f32)>, f32) = (0.0, 0.0, None, 0.0);

pub fn run(ui: &mut Ui) {
    let row = super::bottom_row(ui);
    unsafe { ROW = (row.lo, row.hi, row.bar, ui.u(10.0)) };
    // The whole panel at `[HUD] InfoScale`: its close-up, words, bars and systems alike.
    let scale = ui.scale;
    ui.scale *= crate::config::get().hud.info_scale;
    run_scaled(ui);
    ui.scale = scale;
}

fn run_scaled(ui: &mut Ui) {
    let hover_craft = info::take_hover();
    if hud::hidden(hud::ship_display()) || crate::engine::api::ingame::hud_hidden() {
        unsafe { RECT = None };
        return;
    }
    let face = info::face();
    let obj = info::current();
    let mut tip = Tip::None;
    let r = match face {
        Face::Single | Face::Builder if obj != 0 => {
            let s = info::single(obj);
            log_once(face, &s);
            Some(single(ui, &s, face == Face::Builder, &mut tip))
        }
        Face::Group => group(ui, &mut tip),
        _ => None,
    };
    unsafe { RECT = r.map(|r| (r, crate::rt::now())) };
    if hover_craft != 0 && hover_craft != obj {
        hover_card(ui, hover_craft, r);
    }
    tooltip(ui, tip, r);
}

fn log_once(face: Face, s: &Single) {
    let t = |x: &Option<Text>| x.as_ref().map_or(String::new(), |t| crate::sfmt!("{}{}", t.label, t.text));
    let mut line = crate::sfmt!("info: {:?} {} | {}", face, t(&s.name), t(&s.class));
    for st in &s.stats {
        line.push_str(&crate::sfmt!(" | {}{}", st.label, st.text));
    }
    if let Some(h) = &s.hull {
        line.push_str(&crate::sfmt!(" | hull {:.0}/{:.0}", h.value, h.max));
    }
    if let Some(t) = &s.shield_text {
        line.push_str(&crate::sfmt!(" | shield {}{}", t.label, t.text));
    }
    for (k, b) in &s.bars {
        line.push_str(&crate::sfmt!(" | {:?} {:.0}/{:.0}", k, b.value, b.max));
    }
    for sy in &s.systems {
        line.push_str(&crate::sfmt!(" | {}{}{}", sy.text.label, sy.text.text, if sy.state.repair_left > 0.01 { "(damaged)" } else { "" }));
    }
    #[allow(static_mut_refs)]
    let last = unsafe { &mut LAST_LOG };
    // Numbers change all the time: log a change of object or of parts only.
    let key = crate::sfmt!("{:?}{:#x}{}{}{}", face, s.obj, s.stats.len(), s.bars.len(), s.systems.len());
    if *last != key {
        crate::log!("{}", line);
        *last = key;
    }
}

// ---- drawing helpers ---------------------------------------------------------------------

/// A game sprite fitted into `r`, its aspect kept, tinted.
fn sprite_in(ui: &mut Ui, sp: usize, r: R, tint: Color) -> bool {
    let Some((tex, uv)) = sprite::art(sp) else { return false };
    let (tw, th) = crate::gfx::tex_size(tex);
    let (pw, ph) = ((uv[2] - uv[0]).abs() * tw as f32, (uv[3] - uv[1]).abs() * th as f32);
    if pw <= 0.0 || ph <= 0.0 {
        return false;
    }
    let s = (r.w / pw).min(r.h / ph);
    let (w, h) = (pw * s, ph * s);
    ui.draw.image_uv(tex, R::new(r.x + (r.w - w) * 0.5, r.y + (r.h - h) * 0.5, w, h), uv, tint);
    true
}

/// A stock colour that says something (red crew, a yellow system) kept; the plain
/// white and grey stock prints everything else in become the theme's text colour.
fn status_colour(ui: &Ui, c: [f32; 3]) -> Color {
    let max = c[0].max(c[1]).max(c[2]);
    let min = c[0].min(c[1]).min(c[2]);
    if max <= 0.0 || (max - min) / max < 0.3 {
        ui.theme.text
    } else {
        mix(info::colour(c), 0xffffffff, 0.15)
    }
}

fn text_w(ui: &Ui, s: &str, size: f32, w: Weight) -> f32 {
    let font = match w {
        Weight::Regular => crate::text::font(),
        Weight::Bold => crate::text::font_bold(),
    };
    crate::text::measure_with(font, s, ui.u(size)).0
}

/// One line of text in `r`, clipped to it.
fn line(ui: &mut Ui, r: R, s: &str, size: f32, c: Color, w: Weight, align: Align) {
    ui.draw.push_clip(r);
    ui.text_in(r, s, size, align, c, w);
    ui.draw.pop_clip();
}

/// The hull's colour: the theme's status colours by what is left.
pub(super) fn hull_colour(ui: &Ui, f: f32) -> Color {
    let t = &ui.theme;
    if f > 0.6 {
        mix(t.warn, t.good, (f - 0.6) / 0.4)
    } else if f > 0.3 {
        mix(t.bad, t.warn, (f - 0.3) / 0.3)
    } else {
        t.bad
    }
}

/// A system's wireframe part or icon colour: the theme's text when intact, toward
/// `bad` with the damage, `warn` on the flash while it is repaired (stock: white, red,
/// yellow).
pub(super) fn system_colour(ui: &Ui, st: &info::SystemState, flash: bool) -> Color {
    let t = &ui.theme;
    if st.repairing && flash {
        t.warn
    } else if st.repair_left > 0.01 {
        mix(t.text, t.bad, 0.45 + 0.55 * st.repair_left)
    } else {
        t.text
    }
}

/// The wireframe of a unit in `r`: each system's part in its colour, or the whole one.
fn wireframe(ui: &mut Ui, obj: usize, r: R) {
    let Some(w) = info::wire(obj) else { return };
    let flash = info::flash();
    if w.whole {
        let c = if info::whole_damaged(obj) { ui.theme.bad } else { ui.theme.text };
        sprite_in(ui, w.sprites[0], r, c);
        return;
    }
    for (i, &sp) in w.sprites.iter().enumerate() {
        if sp == 0 {
            continue;
        }
        let c = match info::system_state(obj, i) {
            Some(st) => system_colour(ui, &st, flash),
            None => ui.theme.text,
        };
        sprite_in(ui, sp, r, c);
    }
}

/// A craft live, close up, in `r` (`engine::closeup`, `[HUD] InfoCamera`): the picture
/// asked for this frame is drawn by the engine before the next, so the first frame of
/// a unit (or with the close-up unavailable) shows its wireframe. False when nothing
/// was drawn.
fn closeup(ui: &mut Ui, s: &Single, r: R) -> bool {
    if !closeup_on(s) {
        return false;
    }
    let px = [libm::roundf(r.x) as i32, libm::roundf(r.y) as i32, libm::roundf(r.w) as i32, libm::roundf(r.h) as i32];
    let Some(tex) = closeup::request(s.obj, px) else { return false };
    let at = R::new(px[0] as f32, px[1] as f32, px[2] as f32, px[3] as f32);
    let t = ui.theme;
    ui.draw.image(tex, at, 0xffffffff);
    // A soft vignette into the panel at the edges, and the panel's edge around it.
    let v = ui.u(10.0);
    let edge = fade(t.panel, 0.0);
    ui.draw.rect_vgrad(R::new(at.x, at.y, at.w, v), fade(t.panel, 0.55), edge);
    ui.draw.rect_vgrad(R::new(at.x, at.bottom() - v, at.w, v), edge, fade(t.panel, 0.55));
    ui.draw.frame(at, ui.u(t.edge).max(1.0), t.panel_edge);
    true
}

/// Whether `s` gets the close-up in place of its wireframe.
fn closeup_on(s: &Single) -> bool {
    crate::config::get().hud.info_camera && s.craft && !s.planet && closeup::available()
}

/// A bar in a row: its icon or name at the left, the bar, its value at the right.
fn bar_with(ui: &mut Ui, r: R, f: f32, col: Color, left: &str, right: &str) {
    bar_icon(ui, r, f, col, 0, left, right, ui.theme.small_size)
}

/// `size` is the text's size (the one-object face prints smaller: `FONT`).
fn bar_icon(ui: &mut Ui, r: R, f: f32, col: Color, icon: usize, left: &str, right: &str, size: f32) {
    let t = ui.theme;
    let has_icon = icon != 0 && sprite::art(icon).is_some();
    let lw = if has_icon { r.h + ui.u(6.0) } else if left.is_empty() { 0.0 } else { ui.u(BAR_LABEL) };
    let vw = ui.u(BAR_VALUE);
    if has_icon {
        sprite_in(ui, icon, R::new(r.x, r.y, r.h, r.h), t.text);
    } else if !left.is_empty() {
        line(ui, R::new(r.x, r.y, lw - ui.u(4.0), r.h), left, size, t.text_dim, Weight::Regular, Align::Left);
    }
    let bh = (r.h * 0.6).max(4.0);
    let br = R::new(r.x + lw, r.y + (r.h - bh) * 0.5, r.w - lw - vw, bh);
    theme::bar(ui, br, f, Some(col));
    if !right.is_empty() {
        line(ui, R::new(r.right() - vw, r.y, vw, r.h), right, size, t.text, Weight::Bold, Align::Right);
    }
}

/// `label` + `text` as stock prints them, with the label's trailing colon trimmed.
fn label_of(t: &Text) -> String {
    String::from(t.label.trim().trim_end_matches(':').trim())
}

// ---- one object ------------------------------------------------------------------------

const W_SINGLE: f32 = 600.0;
const BAR_H: f32 = 20.0;
const BAR_LABEL: f32 = 70.0;
const BAR_VALUE: f32 = 78.0;
const STAT_H: f32 = 24.0;
const SYS_H: f32 = 34.0;
// The one-object face is the smaller one (HUD.md, "The one-object face"): its own
// sizes, the shared ones above being the group face's and the bars'.
const W_ONE: f32 = 575.0;
/// The camera frame's side (was 150), 0.8 of it for a structure.
const WIRE: f32 = 123.0;
const BAR_H_ONE: f32 = 17.0;
const SYS_H_ONE: f32 = 28.0;
/// Text sizes of the face, against the theme's (was 1.0).
const FONT: f32 = 0.9;
/// Padding and row gap, against the theme's (was 1.0).
const PAD_ONE: f32 = 0.65;
const GAP_ONE: f32 = 0.7;
const QUEUE_CELL: f32 = 44.0;

/// The narrowest the one-object panel goes, against `W_ONE`: its bars are long and the five
/// system boxes tighten, but the close-up, the name and the figures keep their size.
const W_ONE_MIN: f32 = 0.8;

/// The one-object panel's width (HUD.md, "The bottom row"): `W_ONE`, less where the row is
/// short. With the bar beside the minimap the panel takes the room left between the bar and
/// the unit view (or the screen's edge), if that is at least `W_ONE_MIN` of its width;
/// else the bar goes above the minimap and the panel the whole row between the minimap and
/// the unit view. It never goes past the screen, so no aspect makes it overlap another panel.
fn one_width(ui: &Ui) -> f32 {
    let want = ui.u(W_ONE);
    let (lo, hi, bar, m) = unsafe { ROW };
    let row = (hi - lo - 2.0 * m).max(0.0);
    let beside = bar.map(|(bw, _)| hi - m - (libm::ceilf(lo + m + bw + m) + 1.0) - 1.0);
    let w = match beside {
        Some(b) if b >= want * W_ONE_MIN => want.min(b),
        _ if row > 0.0 => want.min(row),
        _ => want,
    };
    w.min(ui.w - ui.u(20.0))
}

fn single(ui: &mut Ui, s: &Single, builder: bool, tip: &mut Tip) -> R {
    let t = ui.theme;
    let pad = ui.u(t.pad * PAD_ONE);
    let gap = ui.u(t.gap * GAP_ONE);
    let (hs, ss, ts, ms) = (t.heading_size * FONT, t.small_size * FONT, t.text_size * FONT, t.micro_size * FONT);
    // Heights, top to bottom, in pixels.
    let head = ui.u(hs + 3.0) + if s.class.is_some() { ui.u(ss + 2.0) } else { 0.0 };
    let queue = if builder { info::queue(s.obj) } else { alloc::vec![(0, 0); info::queue_len()] };
    // Only what is queued is drawn: an idle builder has no queue row, and no
    // construction bar standing at 0%.
    let queued = queue.iter().filter(|q| q.0 != 0).count();
    let bars: Vec<&(BarKind, info::Bar)> = s
        .bars
        .iter()
        .filter(|(k, b)| !(builder && queued == 0 && matches!(k, BarKind::Construction) && b.fraction() <= 0.0))
        .collect();
    let n_bars = s.hull.is_some() as usize + (s.shields.is_some() || s.shield_text.is_some()) as usize + bars.len();
    let bars_h = n_bars as f32 * (ui.u(BAR_H_ONE) + ui.u(3.0));
    let stats_h = if s.stats.is_empty() { 0.0 } else { ui.u(STAT_H * 0.9) + gap };
    let right_h = head + gap + bars_h + stats_h;
    let top_h = right_h.max(ui.u(WIRE * if s.craft { 1.0 } else { 0.8 }));
    let sys_h = if s.systems.is_empty() { 0.0 } else { ui.u(SYS_H_ONE) + gap };
    let queue_h = if queued > 0 { ui.u(QUEUE_CELL) + gap + ui.u(ms + 4.0) } else { 0.0 };
    let w = one_width(ui);
    // The frame's own bars (an LCARS frame's top and bottom) come on top of the padding.
    let (_, ft, _, fb) = theme::frame_margins(ui);
    let h = pad * 2.0 + top_h + sys_h + queue_h + ft + fb;
    let outer = place(ui, w, h);
    // Lamps in the frame (Starfleet): the info panel stands where Roots' has them.
    ui.panel_lit(outer);
    let inner = theme::panel_inner(ui, outer).inset(pad - ui.u(t.pad));

    // The wireframe, at the left.
    let wire_side = ui.u(WIRE).min(top_h);
    let wr = R::new(inner.x, inner.y + (top_h - wire_side) * 0.5, wire_side, wire_side);
    if !closeup(ui, s, wr) {
        wireframe(ui, s.obj, wr.inset(ui.u(4.0)));
    }
    let (slowed, spy) = info::effects(s.obj);
    if slowed || spy {
        let (gs, rs) = info::effect_sprites();
        let isz = ui.u(26.0);
        if slowed {
            sprite_in(ui, gs, R::new(wr.x, wr.y, isz, isz), 0xffffffff);
        }
        if spy {
            sprite_in(ui, rs, R::new(wr.right() - isz, wr.y, isz, isz), 0xffffffff);
        }
    }
    let wire_id = ui.id("info.wire");
    let (wire_hot, _, _) = ui.interact(wire_id, wr);
    if wire_hot {
        *tip = Tip::Comp(info_wire_comp(), wr);
    }

    // The words, at the right of it.
    let x = wr.right() + gap * 1.5;
    let cw = inner.right() - x;
    let mut y = inner.y;
    let emblem = ui.u(34.0);
    let name_w = if s.race_icon != 0 { cw - emblem - gap } else { cw };
    if s.race_icon != 0 {
        sprite_in(ui, s.race_icon, R::new(inner.right() - emblem, y, emblem, emblem), 0xffffffff);
    }
    let name = s.name.as_ref().map(|n| n.text.clone()).filter(|n| !n.is_empty());
    let class = s.class.as_ref().map(|c| c.text.clone()).unwrap_or_default();
    let (title, sub) = match name {
        Some(n) => (n, class),
        None => (class, String::new()),
    };
    let title = if t.caps_titles { theme::caps(&title) } else { title };
    let tr = R::new(x, y, name_w, ui.u(hs + 3.0));
    line(ui, tr, &title, hs, t.title, Weight::Bold, Align::Left);
    if let Some(n) = s.name.as_ref().or(s.class.as_ref()) {
        let id = ui.id("info.name");
        if ui.interact(id, tr).0 {
            *tip = Tip::Comp(n.comp, tr);
        }
    }
    y += tr.h;
    if !sub.is_empty() {
        let cr = R::new(x, y, name_w, ui.u(ss + 2.0));
        line(ui, cr, &sub, ss, t.text_dim, Weight::Regular, Align::Left);
        if let Some(c) = &s.class {
            let id = ui.id("info.class");
            if ui.interact(id, cr).0 {
                *tip = Tip::Comp(c.comp, cr);
            }
        }
        y += cr.h;
    } else if s.class.is_some() {
        y += ui.u(ss + 2.0);
    }
    y += gap;

    // Bars.
    let bh = ui.u(BAR_H_ONE);
    if let Some(hb) = &s.hull {
        let br = R::new(x, y, cw, bh);
        let f = hb.fraction();
        let txt = s.hull_text.as_ref();
        let left = txt.map_or(String::new(), |t| label_of(t));
        let right = txt.map_or(crate::sfmt!("{:.0}/{:.0}", hb.value, hb.max), |t| t.text.clone());
        bar_icon(ui, br, f, hull_colour(ui, f), txt.map_or(0, |t| t.icon), &left, &right, t.small_size * FONT);
        let id = ui.id("info.hull");
        if ui.interact(id, br).0 {
            *tip = Tip::Comp(hb.comp, br);
        }
        y += bh + ui.u(3.0);
    }
    if s.shields.is_some() || s.shield_text.is_some() {
        let br = R::new(x, y, cw, bh);
        let (now, max) = s.shields.unwrap_or((0.0, 0.0));
        let f = if max > 0.0 { (now / max).clamp(0.0, 1.0) } else { 0.0 };
        let txt = s.shield_text.as_ref();
        let left = txt.map_or(String::new(), |t| label_of(t));
        let right = txt.map_or(crate::sfmt!("{:.0}/{:.0}", now, max), |t| t.text.clone());
        let col = if s.shields_down { t.bad } else { t.fill };
        bar_icon(ui, br, if s.shields_down { 0.0 } else { f }, col, txt.map_or(0, |t| t.icon), &left, &right, t.small_size * FONT);
        if let Some(st) = txt {
            let id = ui.id("info.shield");
            if ui.interact(id, br).0 {
                *tip = Tip::Comp(st.comp, br);
            }
        }
        y += bh + ui.u(3.0);
    }
    for (i, kb) in bars.iter().enumerate() {
        let (kind, b) = (&kb.0, &kb.1);
        let br = R::new(x, y, cw, bh);
        let f = b.fraction();
        let stock = info::colour(b.colour);
        let bright = (stock >> 16 & 0xff).max(stock >> 8 & 0xff).max(stock & 0xff) > 0x60;
        let col = match kind {
            BarKind::Construction => t.accent,
            _ if bright => mix(stock, t.fill, 0.25),
            _ => t.fill,
        };
        let value = match kind {
            BarKind::Construction => crate::sfmt!("{:.0}%", f * 100.0),
            _ => crate::sfmt!("{:.0}", b.value),
        };
        bar_with(ui, br, f, col, "", &value);
        let id = ui.id(&crate::sfmt!("info.bar{}", i));
        if ui.interact(id, br).0 {
            *tip = Tip::Comp(b.comp, br);
        }
        y += bh + ui.u(3.0);
    }

    // Stats: icon and value, in a row.
    if !s.stats.is_empty() {
        let sh = ui.u(STAT_H * 0.9);
        let mut sx = x;
        for (i, st) in s.stats.iter().enumerate() {
            let label = label_of(st);
            let value = st.text.trim();
            let isz = sh;
            let has_icon = st.icon != 0 && sprite::art(st.icon).is_some();
            let lead = if has_icon { isz + ui.u(4.0) } else if !label.is_empty() { text_w(ui, &label, ss, Weight::Regular) + ui.u(5.0) } else { 0.0 };
            let vw = text_w(ui, value, ts, Weight::Bold);
            let item = R::new(sx, y, lead + vw + ui.u(4.0), sh);
            if item.right() > inner.right() {
                break;
            }
            if has_icon {
                sprite_in(ui, st.icon, R::new(sx, y, isz, isz), mix(info::colour(st.icon_colour), 0xffffffff, 0.2));
            } else if !label.is_empty() {
                line(ui, R::new(sx, y, lead, sh), &label, ss, t.text_dim, Weight::Regular, Align::Left);
            }
            line(ui, R::new(sx + lead, y, vw + ui.u(2.0), sh), value, ts, status_colour(ui, st.colour), Weight::Bold, Align::Left);
            let id = ui.id(&crate::sfmt!("info.stat{}", i));
            if ui.interact(id, item).0 {
                *tip = Tip::Comp(st.comp, item);
            }
            sx = item.right() + gap * 2.0;
        }
    }

    // Systems: a chip each along the bottom.
    let mut by = inner.y + top_h + gap;
    if !s.systems.is_empty() {
        let n = s.systems.len() as f32;
        let cwid = (inner.w - gap * (n - 1.0)) / n;
        let sh = ui.u(SYS_H_ONE);
        for (i, sy) in s.systems.iter().enumerate() {
            let r = R::new(inner.x + i as f32 * (cwid + gap), by, cwid, sh);
            let id = ui.id(&crate::sfmt!("info.sys{}", i));
            let (hot, _, _) = ui.interact(id, r);
            let damaged = sy.state.repair_left > 0.01;
            let blink = sy.state.repairing && sy.flash;
            let mut st = State::of(ui, id, hot, false);
            st.focus = blink;
            theme::field(ui, r, st);
            let col = system_colour(ui, &sy.state, sy.flash);
            let isz = sh - ui.u(8.0);
            let icon = if sy.text.icon != 0 { sy.text.icon } else { sy.repair_icon };
            let ir = R::new(r.x + ui.u(6.0), r.y + ui.u(4.0), isz, isz);
            if !sprite_in(ui, icon, ir, col) {
                line(ui, ir, &label_of(&sy.text), ms, col, Weight::Regular, Align::Left);
            }
            let vr = R::new(ir.right() + ui.u(4.0), r.y, r.right() - ir.right() - ui.u(8.0), r.h);
            let value = sy.text.text.trim();
            line(ui, vr, value, ss, if damaged { col } else { status_colour(ui, sy.text.colour) }, Weight::Bold, Align::Right);
            if damaged {
                // What is repaired so far, along the chip's foot.
                let fr = R::new(r.x + ui.u(4.0), r.bottom() - ui.u(5.0), r.w - ui.u(8.0), ui.u(3.0));
                ui.draw.fill(fr, Corners::round(fr.h * 0.5), fade(t.track, 0.9));
                let done = R::new(fr.x, fr.y, fr.w * (1.0 - sy.state.repair_left).clamp(0.0, 1.0), fr.h);
                ui.draw.fill(done, Corners::round(fr.h * 0.5), if sy.state.repairing { t.warn } else { t.bad });
            }
            if hot {
                *tip = Tip::Comp(sy.text.comp, r);
            }
        }
        by += sh + gap;
    }

    // The builder's queue.
    if queued > 0 {
        let cell = ui.u(QUEUE_CELL);
        let qgap = ui.u(6.0);
        let progress = info::build_progress(s.obj).map(|b| b.fraction());
        let mut k = 0.0;
        for (i, &(class, comp)) in queue.iter().enumerate() {
            if class == 0 {
                continue;
            }
            let r = R::new(inner.x + k * (cell + qgap), by, cell, cell);
            k += 1.0;
            let id = ui.id(&crate::sfmt!("info.queue{}", i));
            let (hot, held, clicked) = ui.interact(id, r);
            let mut st = State::of(ui, id, hot, held);
            st.on = i == 0;
            let ink = theme::button_frame(ui, r, st);
            // The wireframe in the theme's text colour, as the unit's own above, wherever
            // the button's ink is dark (LCARS prints black on its lit buttons): the art
            // is drawn lines over a dark opaque fill, so a dark tint made the queued
            // unit a black silhouette (#179).
            let c = if t.form == theme::Form::Lcars { t.text } else { ink };
            if let Some(w) = info::class_wire(class, info::drawn_whole(s.obj)) {
                for &sp in w.sprites.iter().filter(|&&sp| sp != 0) {
                    sprite_in(ui, sp, r.inset(ui.u(5.0)), c);
                }
            }
            if i == 0 {
                if let Some(f) = progress {
                    let pr = R::new(r.x, r.bottom() + ui.u(3.0), r.w, ui.u(ms * 0.5));
                    theme::bar(ui, pr, f, Some(t.accent));
                }
            }
            if hot {
                *tip = Tip::Comp(comp, r);
            }
            if clicked {
                crate::engine::api::sound::click();
                info::cancel(s.obj, i);
            }
        }
    }

    // A click anywhere else on the panel takes the camera to the object.
    let id = ui.id("info.panel");
    let (_, _, clicked) = ui.interact(id, outer);
    if clicked {
        info::look_at(s.obj);
    }
    outer
}

/// The wireframe component, for the wireframe's tooltip.
fn info_wire_comp() -> usize {
    // The stock wireframe's tooltip names the unit's state; it was handed the object
    // by `info::single`'s reads (the one-object face's `WireframeIcon`).
    crate::engine::api::info::wire_comp()
}

// ---- a group ---------------------------------------------------------------------------

/// A unit's tile: its wireframe over its hull. Small: the group shows which units are
/// selected and how they stand, and must stay low over the play area.
const TILE_W: f32 = 46.0;
const TILE_H: f32 = 40.0;
const TILE_GAP: f32 = 4.0;
/// Rows the group takes before it grows wider than the one-object panel (where the
/// screen has room for it).
const ROWS: usize = 3;

fn group(ui: &mut Ui, tip: &mut Tip) -> Option<R> {
    let units = info::group();
    if units.is_empty() {
        return None;
    }
    let t = ui.theme;
    let pad = ui.u(t.pad * 0.75);
    let gap = ui.u(TILE_GAP);
    let (tw, th) = (ui.u(TILE_W), ui.u(TILE_H));
    // The tiles sit inside the frame (an LCARS frame's elbows and bars), padded.
    let (fl, ft, fr, fb) = theme::frame_margins(ui);
    let chrome_w = 2.0 * pad + fl + fr;
    let fit = |w: f32| (((w - chrome_w + gap) / (tw + gap)) as usize).max(1);
    // As wide as the one-object panel, then wider rather than taller than `ROWS`, as
    // far as the screen goes; the rows balanced.
    // Where the bar sits beside the panel (16:9 and wider), no wider than the room
    // beside it, so a big selection grows a row rather than push the bar above the
    // minimap.
    let n = units.len();
    let (lo, hi, bar, m) = unsafe { ROW };
    let beside = bar.map(|(bw, _)| hi - lo - bw - 3.0 * m - 2.0).filter(|&r| r >= ui.u(W_SINGLE));
    let max_cols = fit(beside.unwrap_or(ui.w - ui.u(40.0)).min(ui.w - ui.u(40.0)));
    let cols = fit(ui.u(W_SINGLE)).max(n.div_ceil(ROWS)).min(max_cols).min(n);
    let rows = n.div_ceil(cols);
    let cols = n.div_ceil(rows);
    let w = cols as f32 * tw + (cols - 1) as f32 * gap + chrome_w;
    let h = rows as f32 * th + (rows - 1) as f32 * gap + 2.0 * pad + ft + fb;
    let outer = place(ui, w.max(ui.u(150.0)), h);
    ui.panel_lit(outer);
    let inner = theme::panel_inner(ui, outer).inset(pad - ui.u(t.pad));
    let x0 = inner.x + (inner.w - (cols as f32 * tw + (cols - 1) as f32 * gap)) * 0.5;
    let shift = ui.input.shift || info::shift_held();
    for (i, &u) in units.iter().enumerate() {
        let (c, r) = (i % cols, i / cols);
        let tr = R::new(x0 + c as f32 * (tw + gap), inner.y + r as f32 * (th + gap), tw, th);
        let id = ui.id(&crate::sfmt!("info.unit{}", u));
        let (hot, held, clicked) = ui.interact(id, tr);
        let st = State::of(ui, id, hot, held);
        theme::field(ui, tr, st);
        let bar_h = libm::roundf(ui.u(4.0)).max(3.0);
        let inset = ui.u(3.0);
        let wr = R::new(tr.x + inset, tr.y + inset, tr.w - 2.0 * inset, tr.h - bar_h - 3.0 * inset);
        wireframe(ui, u, wr);
        if let Some(b) = info::hull(u) {
            // A plain strip: the theme's bar insets and stripes its fill, which at
            // this height leaves nothing to read.
            let br = R::new(tr.x + inset + ui.u(1.0), libm::roundf(tr.bottom() - bar_h - inset), tr.w - 2.0 * inset - ui.u(2.0), bar_h);
            let f = b.fraction().clamp(0.0, 1.0);
            ui.draw.fill(br, Corners::round(bar_h * 0.5), t.track);
            if f > 0.0 {
                let fr = R::new(br.x, br.y, (br.w * f).max(bar_h), bar_h);
                ui.draw.fill(fr, Corners::round(bar_h * 0.5), hull_colour(ui, f));
            }
        }
        if hot {
            *tip = Tip::Unit(u, tr);
        }
        if clicked {
            crate::log!("info: group click, shift: ui {} game {}", ui.input.shift, info::shift_held());
            crate::engine::api::sound::click();
            info::select(u, shift);
        }
    }
    Some(outer)
}

// ---- the hover card and tooltips ------------------------------------------------------

/// The craft under the pointer in the 3D view: name, class, shields and hull, in a
/// small card beside the panel (stock's hover strip).
pub(super) fn hover_card(ui: &mut Ui, obj: usize, panel: Option<R>) {
    let t = ui.theme;
    let (name, class) = info::name_and_class(obj);
    let (shield, hull) = info::hover_texts(obj);
    let mut lines: Vec<(String, f32, Color, Weight)> = Vec::new();
    if let Some(n) = name.filter(|n| !n.text.is_empty()) {
        lines.push((n.text, t.text_size, t.title, Weight::Bold));
    }
    if let Some(c) = class.filter(|c| !c.text.is_empty()) {
        lines.push((c.text, t.small_size, t.text_dim, Weight::Regular));
    }
    let hb = info::hull(obj);
    if lines.is_empty() && hb.is_none() {
        return;
    }
    // The content's size; the card is that plus the frame's own margins (an LCARS
    // frame's elbows take the left and the top and bottom bars), so no text runs
    // under the frame.
    let bar_h = ui.u(BAR_H);
    let n_bars = hb.is_some() as usize;
    let content_h = lines.iter().map(|l| ui.u(l.1 + 4.0)).sum::<f32>() + n_bars as f32 * (bar_h + ui.u(4.0));
    let probe = R::new(0.0, 0.0, ui.u(300.0), ui.u(300.0));
    let room = theme::panel_inner(ui, probe);
    let w = ui.u(300.0);
    let h = content_h + (probe.h - room.h);
    let (x, y) = match panel {
        // Beside the panel, at its right, when there is room before the unit view; else
        // above its right end.
        Some(p) if unsafe { ROW.1 } - p.right() >= w + ui.u(16.0) => (p.right() + ui.u(8.0), p.bottom() - h),
        Some(p) => (p.right() - w, p.y - h - ui.u(8.0)),
        None => ((ui.w - w) * 0.5, ui.h - h - ui.u(10.0)),
    };
    let r = R::new(x.max(ui.u(4.0)), y.max(ui.u(4.0)), w, h);
    theme::panel(ui, r);
    let inner = theme::panel_inner(ui, r);
    let mut yy = inner.y;
    for (s, size, c, wt) in &lines {
        line(ui, R::new(inner.x, yy, inner.w, ui.u(size + 4.0)), s, *size, *c, *wt, Align::Left);
        yy += ui.u(size + 4.0);
    }
    if let Some(b) = hb {
        let f = b.fraction();
        let left = shield.map_or(String::new(), |s| crate::sfmt!("{}{}", s.label, s.text));
        let right = hull.map_or(crate::sfmt!("{:.0}/{:.0}", b.value, b.max), |h| crate::sfmt!("{}{}", h.label, h.text));
        bar_with(ui, R::new(inner.x, yy, inner.w, bar_h), f, hull_colour(ui, f), left.trim(), right.trim());
    }
}

pub(super) fn tooltip(ui: &mut Ui, tip: Tip, panel: Option<R>) {
    let h = hv();
    let (key, at) = match tip {
        Tip::None => (0, R::default()),
        Tip::Comp(c, r) => (c, r),
        Tip::Unit(u, r) => (u, r),
    };
    let now = ui.time();
    if key != h.key {
        h.key = key;
        h.since = now;
        h.tip = None;
    }
    if key == 0 || !ui.waited(h.since, 0.35) {
        return;
    }
    let verbose = ui.waited(h.since, 1.5);
    let stale = match &h.tip {
        Some((v, when, _)) => *v != verbose || now - when > 0.5,
        None => true,
    };
    if stale {
        let text = match tip {
            Tip::Comp(c, _) => info::tooltip(c, verbose).or_else(|| info::tooltip(c, false)).unwrap_or_default(),
            Tip::Unit(u, _) => {
                let (n, c) = info::name_and_class(u);
                let mut s = n.map_or(String::new(), |n| n.text);
                if let Some(c) = c.filter(|c| !c.text.is_empty()) {
                    if !s.is_empty() {
                        s.push('\n');
                    }
                    s.push_str(&c.text);
                }
                s
            }
            Tip::None => String::new(),
        };
        if h.tip.is_none() {
            crate::log!("info: tooltip {:#x}: {:?}", key, text);
        }
        h.tip = Some((verbose, now, clean(&text)));
    }
    let Some((_, _, text)) = &h.tip else { return };
    if text.is_empty() {
        return;
    }
    let text = text.clone();
    let maxw = ui.u(460.0);
    let (w, th) = theme::tooltip_size(ui, &text, maxw);
    let top = panel.map_or(at.y, |p| p.y.min(at.y));
    let x = at.x.min(ui.w - w - ui.u(4.0)).max(ui.u(4.0));
    let y = (top - th - ui.u(6.0)).max(ui.u(4.0));
    // Last of the frame, over the bar (which may sit above the panel).
    ui.overlay(move |ui| theme::tooltip(ui, R::new(x, y, w, th), &text, 1.0));
}

/// The game's tooltip strings mark a hotkey's letter with `^`.
fn clean(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() {
        if c != '^' && c != '\r' && c != '\0' {
            o.push(c);
        }
    }
    // Printf's escaped percent sign comes through as written.
    String::from(o.replace("%%", "%").trim())
}

// ---- placement --------------------------------------------------------------------------

/// The panel's place, at the bottom, in the row between the minimap and the unit view
/// (HUD.md, "The bottom row"): centred on the screen, unless the bar then has no room
/// at its left; then moved right just far enough for the bar to sit beside it, if the
/// row is wide enough for both (16:9 and wider). Else centred (the bar goes above the
/// minimap), and kept inside the row where it fits.
fn place(ui: &Ui, w: f32, h: f32) -> R {
    let (lo, hi, bar, m) = unsafe { ROW };
    let centred = (ui.w - w) * 0.5;
    let beside = bar.map(|(bw, _)| centred.max(libm::ceilf(lo + m + bw + m) + 1.0));
    let x = match beside {
        Some(x) if x + w <= hi - m => x,
        // Clear of the minimap and the unit view when the row holds the panel.
        _ if hi - lo - 2.0 * m >= w => centred.clamp(lo + m, hi - m - w),
        _ => centred,
    };
    R::new(libm::roundf(x), libm::roundf(ui.h - m - h), libm::roundf(w), libm::roundf(h))
}
