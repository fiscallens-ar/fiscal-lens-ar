/* ==========================================================================
 * FiscalLens micro-interactions: the shared machinery for the four motions
 * (pill glide, skeleton handoff, origin-aware panels, search expand).
 *
 * Plain script, loaded before app.js, exposing one global: `Interactions`.
 * Rules every helper follows (see docs/MICRO-INTERACTIONS.md):
 *  - Animate transform and opacity only. The one exception is the search field's
 *    width, which is absolutely positioned so its layout never touches siblings,
 *    and which only grows into free space, never over another control.
 *  - Read layout first, then write, in the same frame. Never read during an
 *    animation loop; there are no animation loops.
 *  - Durations come from CSS custom properties (--motion-*). Under
 *    prefers-reduced-motion they are 0ms, and the helpers skip motion entirely.
 *  - Nothing waits for an animation to finish before content is usable.
 * ========================================================================== */
(function () {
  "use strict";

  const root = document.documentElement;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  /** A duration token such as `--motion-fast: 180ms`, in milliseconds. 0 when motion is reduced. */
  function duration(token) {
    if (reducedMotion.matches) return 0;
    const raw = getComputedStyle(root).getPropertyValue(token).trim();
    const value = parseFloat(raw);
    if (!Number.isFinite(value) || value <= 0) return 0;
    return raw.endsWith("ms") ? value : value * 1000;
  }

  function easing(token, fallback = "ease-out") {
    return getComputedStyle(root).getPropertyValue(token).trim() || fallback;
  }

  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

  /**
   * An element's layout box in viewport coordinates, with its own transform
   * removed. getBoundingClientRect() alone would report the scaled box halfway
   * through an open animation, and an origin computed from it would be off.
   * Handles translate and scale (what these panels use), not rotation.
   */
  function layoutRect(element) {
    const width = element.offsetWidth;
    const height = element.offsetHeight;
    if (!width || !height) return null;
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    const matrix = new DOMMatrixReadOnly(style.transform === "none" ? undefined : style.transform);
    const [originX = 0, originY = 0] = style.transformOrigin.split(" ").map(parseFloat);
    return {
      left: rect.left - (originX * (1 - matrix.a) + matrix.e),
      top: rect.top - (originY * (1 - matrix.d) + matrix.f),
      width,
      height,
    };
  }

  /**
   * The transform-origin (in px, relative to `panel`) that points at `source`,
   * a trigger element or a DOMRect. It is clamped to at most `slack` px outside
   * the panel: an origin far away (a card near the bottom of a long page) would
   * make the panel fly in from off screen instead of growing out of its trigger.
   */
  function originToward(panel, source, slack = 24) {
    const box = layoutRect(panel);
    const from = source instanceof Element ? source.getBoundingClientRect() : source;
    if (!box || !from || !(from.width || from.height)) return null;
    const x = from.left + from.width / 2 - box.left;
    const y = from.top + from.height / 2 - box.top;
    return {
      x: clamp(x, -slack, box.width + slack),
      y: clamp(y, -slack, box.height + slack),
    };
  }

  function setOrigin(panel, origin, prefix = "--origin") {
    if (origin) {
      panel.style.setProperty(`${prefix}-x`, `${Math.round(origin.x)}px`);
      panel.style.setProperty(`${prefix}-y`, `${Math.round(origin.y)}px`);
    } else {
      panel.style.removeProperty(`${prefix}-x`);
      panel.style.removeProperty(`${prefix}-y`);
    }
  }

  /**
   * Places a position: fixed panel next to its trigger, clamped inside the
   * viewport, and points its transform-origin back at the trigger.
   * Opens below the trigger, or above it when there is clearly more room there.
   * The panel must be displayed (not display: none) when this runs.
   */
  function placeAnchored(panel, trigger, { gap = 8, margin = 12, align = "end" } = {}) {
    const anchor = trigger.getBoundingClientRect();
    const viewportWidth = root.clientWidth; // excludes a classic scrollbar
    const viewportHeight = window.innerHeight;
    const width = Math.min(panel.offsetWidth, viewportWidth - margin * 2);
    const naturalHeight = panel.scrollHeight;

    let left = align === "end" ? anchor.right - width : anchor.left;
    left = clamp(left, margin, Math.max(margin, viewportWidth - margin - width));

    const roomBelow = viewportHeight - anchor.bottom - gap - margin;
    const roomAbove = anchor.top - gap - margin;
    const below = roomBelow >= Math.min(naturalHeight, 240) || roomBelow >= roomAbove;
    const room = Math.max(120, below ? roomBelow : roomAbove);
    const height = Math.min(naturalHeight, room);
    const top = below ? anchor.bottom + gap : Math.max(margin, anchor.top - gap - height);

    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
    panel.style.maxHeight = `${Math.floor(room)}px`;
    setOrigin(panel, {
      x: clamp(anchor.left + anchor.width / 2 - left, 0, width),
      y: below ? 0 : height,
    });
    return { below };
  }

  /* ------------------------------------------------------------------------
   * Tap pill glide
   *
   * One highlight element slides between options instead of each option
   * painting its own background. FLIP: the glider is set straight to its final
   * size and position, then a transform animation plays from where it was.
   * Interrupting (rapid taps) starts from the current on-screen position, read
   * from the running animation's computed transform, so it never jumps.
   * ---------------------------------------------------------------------- */
  class Glider {
    constructor(group, { item = "[role='radio']", active = "[aria-checked='true']" } = {}) {
      this.group = group;
      this.activeSelector = active;
      this.placed = false;
      this.animation = null;
      this.frame = 0;

      this.element = document.createElement("span");
      this.element.className = "pill-glider";
      this.element.setAttribute("aria-hidden", "true");
      group.insertBefore(this.element, group.firstChild);

      // Option widths change when web fonts arrive and on resize; the group
      // itself changes size when the drawer opens or the layout switches.
      if ("ResizeObserver" in window) {
        this.observer = new ResizeObserver(() => this.schedule());
        this.observer.observe(group);
        group.querySelectorAll(item).forEach((option) => this.observer.observe(option));
      } else {
        window.addEventListener("resize", () => this.schedule(), { passive: true });
      }
      document.fonts?.ready?.then(() => this.schedule());
    }

    /** Coalesces bursts of resize notifications into one placement per frame. */
    schedule() {
      cancelAnimationFrame(this.frame);
      this.frame = requestAnimationFrame(() => this.move({ animate: false }));
    }

    /** Where the glider is on screen right now, in the group's coordinates. */
    currentBox() {
      const style = getComputedStyle(this.element);
      const matrix = new DOMMatrixReadOnly(style.transform === "none" ? undefined : style.transform);
      return {
        x: matrix.e,
        y: matrix.f,
        width: this.element.offsetWidth * matrix.a,
        height: this.element.offsetHeight * matrix.d,
      };
    }

    /** The active option's box in the group's (scrolled) content coordinates. */
    targetBox(target) {
      const group = this.group;
      if (!group.offsetWidth || !group.offsetHeight || !target.offsetWidth) return null;
      const groupRect = group.getBoundingClientRect();
      const rect = target.getBoundingClientRect();
      // Divide out any scale on an ancestor (the drawer mid-animation).
      const scaleX = groupRect.width / group.offsetWidth || 1;
      const scaleY = groupRect.height / group.offsetHeight || 1;
      return {
        x: (rect.left - groupRect.left) / scaleX - group.clientLeft + group.scrollLeft,
        y: (rect.top - groupRect.top) / scaleY - group.clientTop + group.scrollTop,
        width: rect.width / scaleX,
        height: rect.height / scaleY,
      };
    }

    move({ animate = true } = {}) {
      const target = this.group.querySelector(this.activeSelector);
      // Reads first: the target box and (if animating) the glider's current box.
      const to = target ? this.targetBox(target) : null;
      if (!to) {
        // Hidden or not laid out yet: the active option falls back to its own
        // background (CSS keys that off .has-glider) until a resize places us.
        this.group.classList.remove("has-glider");
        this.placed = false;
        return;
      }
      const ms = animate && this.placed ? duration("--motion-fast") : 0;
      const from = ms ? this.currentBox() : null;

      // Then writes.
      this.animation?.cancel();
      this.animation = null;
      this.element.style.width = `${to.width}px`;
      this.element.style.height = `${to.height}px`;
      this.element.style.transform = `translate(${to.x}px, ${to.y}px)`;
      this.group.classList.add("has-glider");
      this.placed = true;

      if (!from || !from.width || !from.height) return;
      const still = Math.abs(from.x - to.x) < 0.5 && Math.abs(from.y - to.y) < 0.5
        && Math.abs(from.width - to.width) < 0.5 && Math.abs(from.height - to.height) < 0.5;
      if (still) return;
      this.animation = this.element.animate(
        [
          { transform: `translate(${from.x}px, ${from.y}px) scale(${from.width / to.width}, ${from.height / to.height})` },
          { transform: `translate(${to.x}px, ${to.y}px)` },
        ],
        { duration: ms, easing: easing("--ease-flow") }
      );
    }
  }

  /**
   * Radio-group keyboard behaviour (WAI-ARIA APG): Tab enters on the checked
   * option, arrows move and select, Home/End jump. One delegated listener per
   * group, so options can be rebuilt without re-binding anything.
   */
  function rovingRadios(group, { onSelect }) {
    group.addEventListener("click", (event) => {
      const option = event.target.closest("[role='radio']");
      if (option && group.contains(option)) onSelect(option, { via: "pointer" });
    });
    group.addEventListener("keydown", (event) => {
      const options = [...group.querySelectorAll("[role='radio']")];
      const index = options.indexOf(document.activeElement);
      if (index === -1 || event.altKey || event.ctrlKey || event.metaKey) return;
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      let next = null;
      if (step) next = options[(index + step + options.length) % options.length];
      else if (event.key === "Home") next = options[0];
      else if (event.key === "End") next = options[options.length - 1];
      if (!next) return;
      event.preventDefault(); // arrows would otherwise scroll the page or the row
      next.focus(); // focus first, so a scrolling row brings it into view
      onSelect(next, { via: "keyboard" });
    });
  }

  /* ------------------------------------------------------------------------
   * Search expand
   *
   * The field sits absolutely positioned inside a fixed-size slot, so its
   * width can change without moving anything else on the page. While focused
   * it widens into the free space beside it, never over another control: a
   * covered control could neither be seen nor clicked. It goes back to the
   * slot's width on blur and on Escape. The resting field is still a real
   * input that shows the query.
   * ---------------------------------------------------------------------- */
  const CONTROLS = "a[href], button, input, select, textarea, [tabindex]";

  class SearchExpander {
    constructor(slot, input) {
      this.slot = slot;
      this.input = input;
      this.expanded = false;
      this.pointerInside = false;

      slot.addEventListener("focusin", () => this.expand());
      // Typing again after Escape collapsed it (focus stays in the field) reopens it.
      // Only while focused: no blur would ever come to close a field opened without focus.
      input.addEventListener("input", () => {
        if (document.activeElement === input) this.expand();
      });
      slot.addEventListener("pointerdown", () => {
        this.pointerInside = true;
        this.expand();
      });
      // Cleared after the click that follows, so a press on the Clear button
      // (which in Safari blurs the input without focusing the button) never
      // collapses the field out from under the pointer.
      document.addEventListener("pointerup", () => setTimeout(() => { this.pointerInside = false; }), true);
      document.addEventListener("pointercancel", () => { this.pointerInside = false; }, true);

      slot.addEventListener("focusout", (event) => {
        if (slot.contains(event.relatedTarget) || this.pointerInside) return;
        this.collapse();
      });

      const container = slot.parentElement;
      if ("ResizeObserver" in window && container) {
        new ResizeObserver(() => { if (this.expanded) this.measure(); }).observe(container);
      }
    }

    /**
     * Widest the field may grow: its own max (--search-open-max, in px), and
     * only into free space. It stops one gap short of the next displayed
     * control on its row, or at the bar's edge. With a control right beside
     * it (the Filters button on phones) it keeps its resting width.
     * All reads, then one write. Left-to-right layouts, like the site.
     */
    measure() {
      const container = this.slot.parentElement;
      if (!container) return;
      const style = getComputedStyle(container);
      const slotRect = this.slot.getBoundingClientRect();
      const gap = parseFloat(style.columnGap) || 12;
      let right = container.getBoundingClientRect().right - (parseFloat(style.paddingRight) || 0);
      container.querySelectorAll(CONTROLS).forEach((control) => {
        if (this.slot.contains(control)) return;
        const rect = control.getBoundingClientRect();
        if (!rect.width || !rect.height) return; // not displayed
        if (rect.bottom <= slotRect.top || rect.top >= slotRect.bottom) return; // on another row
        if (rect.left < slotRect.right - 1) return; // not to the right of the field
        right = Math.min(right, rect.left - gap);
      });
      const wanted = parseFloat(getComputedStyle(this.slot).getPropertyValue("--search-open-max")) || 480;
      const open = Math.max(slotRect.width, Math.min(wanted, right - slotRect.left));
      this.slot.style.setProperty("--search-open-w", `${Math.floor(open)}px`);
    }

    expand() {
      if (this.expanded) return;
      this.measure();
      this.expanded = true;
      this.slot.classList.add("is-expanded");
    }

    collapse() {
      if (!this.expanded) return;
      this.expanded = false;
      this.slot.classList.remove("is-expanded");
    }
  }

  window.Interactions = Object.freeze({
    duration,
    easing,
    clamp,
    layoutRect,
    originToward,
    setOrigin,
    placeAnchored,
    Glider,
    rovingRadios,
    SearchExpander,
    reducedMotion,
  });
})();
