# Micro-interactions

FiscalLens has four small motions: the **pill glide**, the **skeleton handoff**, **origin-aware panels** and the **search expand**. They help people see where something came from and what changed. None of them is decoration, and none of them ever makes anyone wait.

This file explains how each one works, which edge cases it handles, how to reuse the pieces, and the mistakes that are easy to make. The code lives in:

| File | What it holds |
|---|---|
| [`interactions.js`](../interactions.js) | The shared machinery, as one global, `Interactions`. It loads before `app.js`. |
| [`app.js`](../app.js) | Where the machinery is wired to the page (search for `motion.`). |
| [`styles.css`](../styles.css) | The duration and easing tokens, the transitions, and the reduced-motion block. |
| [`tests/ui-tests.html`](../tests/ui-tests.html) | The checks, under "Pill glide", "Search expand" and "A fresh visit". |

## The rules every motion follows

1. **Only `transform` and `opacity` are animated.** The browser can run those without redoing layout. The one exception is the search field's width, explained below.
2. **Durations are tokens, from 160 to 260 ms.** They live at the top of `styles.css`:

   | Token | Value | Used for |
   |---|---|---|
   | `--motion-fast` | 180ms | pill glide, search expand |
   | `--motion-base` | 220ms | skeleton handoff, Sunday Brief popover, filter drawer |
   | `--motion-dialog` | 260ms | the bill view opening from its card |
   | `--motion-exit` | 160ms | anything closing (closing is quicker than opening) |
   | `--ease-flow` | `cubic-bezier(0.22, 1, 0.36, 1)` | opening and moving |
   | `--ease-exit` | `cubic-bezier(0.4, 0, 1, 1)` | closing |

3. **Reduced motion means no motion.** Under `prefers-reduced-motion: reduce`, every token is `0ms`. `Interactions.duration()` then returns 0, and the JavaScript skips the animation entirely instead of running a 0 ms one.
4. **Nothing waits for an animation.** Content can be clicked and read from the first frame. When an animation is interrupted, the new one starts from wherever the old one is on screen.
5. **Read, then write.** Each helper measures everything it needs first, then changes styles once. There are no animation loops that measure on every frame.

## 1. Pill glide (the topic chips)

**What you see:** a single highlight slides from the old topic to the new one.

**How it works:**
- `Interactions.Glider` adds one `span.pill-glider` to the group.
- On a change, it uses FLIP. It sets the glider straight to the new chip's size and position. Then it plays a transform animation, using the Web Animations API, from where the glider was.
- If you tap again mid-slide, it reads the glider's current on-screen transform and starts from there. It never jumps back.

**Keyboard:** the chips are a WAI-ARIA radio group (`rovingRadios` in app.js, so the keys work even when interactions.js doesn't load).
- Tab lands on the checked chip.
- The arrow keys move and select, and wrap around at the ends.
- Home and End jump to the first and last chip.
- One delegated listener serves the whole group, so the chips can be rebuilt without binding anything again.

**Edge cases handled:**
- **Web fonts arriving, a resize, the drawer opening.** These change the chips' widths. A `ResizeObserver` watches the group and every chip, then places the glider again without animating, at most once per frame.
- **The group is hidden** (the phone drawer is closed). The glider can't measure anything, so it removes `.has-glider` and the checked chip paints its own background until it can be placed.
- **The drawer is mid-animation (scaled).** `targetBox()` divides out the ancestor's scale, so the glider doesn't land in the wrong place.

## 2. Skeleton handoff (loading placeholders)

**What you see:** grey placeholder cards, then the real cards fading in exactly where the placeholders were.

**How it works:**
- `index.html` ships six `.skeleton-card` elements inside `#bill-grid aria-busy="true"`, so something useful shows even before JavaScript runs.
- When data arrives, `applySnapshot` notices placeholders were on screen. It calls `renderBills({ handoff: true })`, which adds `.is-handoff` to the grid for one `--motion-base`.
- The cards' `card-arrive` animation uses `animation-fill-mode: backwards` only. Once it ends, it no longer touches the cards, so hover effects work straight away.
- A link with `?bill=HB1008` opens the bill view before the list has arrived. `showBillSkeleton` puts placeholder lines in the dialog. When the real bill arrives, the dialog's content fades in (`.modal-content.is-handoff`) in the same place, without closing and reopening.

**Edge cases handled:**
- **The placeholder dialog is closed before the data arrives.** The deep link is dropped and nothing pops open later.
- **The load fails.** The `?bill=` address is kept, so "Try again" can still open that bill.
- **The bill doesn't exist** (`?bill=HB9999`). The dialog closes and a notice above the list says no bill matches, and suggests searching the list.
- **A cached copy is shown at once.** There were no placeholders, so there is no fade.

## 3. Origin-aware panels

**What you see:** each panel grows out of whatever opened it, and shrinks back toward it.

| Panel | Grows from | Code |
|---|---|---|
| Bill view (`<dialog>`) | the tapped card (or the Previous/Next button) | `showDialogFrom`, `closeModal` |
| Filter drawer (phones) | the Filters button | `setFilterDrawer` |
| Sunday Brief popover | its button | `setNewsletterOpen`, `Interactions.placeAnchored` |

**How it works:**
- `Interactions.originToward(panel, source, slack)` works out where the trigger's centre is relative to the panel. It returns that as `transform-origin` pixels.
- `setOrigin` writes the result into custom properties (`--origin-x/-y`, `--drawer-origin-x/-y`). CSS reads them.
- The dialog opens with `@starting-style`. It closes with `display` and `overlay` transitions set to `allow-discrete`, so it stays rendered until it has faded out.

**Edge cases handled:**
- **Far-away triggers.** The origin is clamped to at most `slack` px outside the panel (32 px for the dialog). Without the clamp, a card near the bottom of a long page would make the dialog fly in from off screen.
- **Measuring mid-animation.** `layoutRect()` removes the panel's own transform before measuring. `getBoundingClientRect()` alone would report the half-scaled box.
- **The trigger changed while the panel was open.**
  - The bill view shrinks toward the card of the bill being closed. That may be a different card from the one that opened it, after Previous/Next.
  - The drawer measures again on close, because the Filters button widens when its count badge appears.
- **Viewport edges.** `placeAnchored()` keeps the popover inside the window, with a 12 px margin. It opens above the button when there is clearly more room there, and caps its height to the room available.
- **Scrolling and resizing.** The popover follows its button. On phones the brand bar scrolls away, and once the button is off screen the popover closes.
- **Escape and focus.**
  - Escape closes each panel. The drawer and the popover put focus back on their buttons.
  - Closing the bill view puts focus on the headline button of the card of the bill you were last reading, without scrolling, so Tab carries on from there. If Next went past what was on screen, the list scrolls just enough to show that card.
  - A bill that has left the list while open (removed from Saved) hands focus to the first card in sight. A bill opened from a link hands it back to what opened it if that's in sight, or else to the list's heading, so focus never lands somewhere the reader can't see.
- **The page behind the bill view stays still.**
  - While a bill is open the page can't scroll. On systems where scrollbars take up room (Windows, most Linux), hiding the scrollbar would make the page about 15 px wider. Everything behind the dialog would reflow and shift sideways, and a short page would lose its scroll position.
  - `lockPageScroll()` puts the scrollbar's width back as padding (`html.page-locked`), so nothing behind the dialog moves.

## 4. Search expand

**What you see:** the search field widens when you use it and goes back to normal when you leave it.

**How it works:**
- The field is absolutely positioned inside a fixed-size `.search-slot`. Its width can change without moving anything else on the page. This is the one place a non-transform property animates. It is safe because nothing else depends on that width.
- `SearchExpander.measure()` finds the free space. It looks for the nearest visible control to the right of the field on the same row, then lets the field grow up to one gap short of it, or to `--search-open-max` (480px).
  - On phones the Filters button sits right beside the field, so the field keeps its width there.
  - On desktop the topic chips sit at the far end of their row, so the field has room.
- It opens on focus, on a click or tap, and on typing while focused (for example after Escape closed it).
- It closes on blur. Escape clears the text first; a second Escape closes the field and leaves focus in it.
- The resting field is still a real input that shows the query. The `/` shortcut jumps to it.

**Edge cases handled:**
- **Clicking Clear (×) mid-edit.**
  - Clear calls `preventDefault()` on `mousedown`, so the field keeps focus.
  - Some browsers blur the field during the press anyway. A `pointerInside` flag ignores a blur that happens between pointerdown and the next pointerup.
- **A control appearing or moving** (the window resizes, the layout switches). A `ResizeObserver` measures the free space again while the field is open.
- **Text arriving without focus.** Code that changes the query (`setQuery`) doesn't fire `input`, and the expander only opens on `input` while the field is focused. A field opened without focus would never get the blur that closes it.

## How to reuse the pieces

**Another radio group with a glider:**
```js
const glider = new Interactions.Glider(groupElement); // options are [role="radio"]
rovingRadios(groupElement, { // in app.js
  onSelect(option) {
    // update aria-checked and tabindex on every option, apply the choice, then:
    glider.move();
  },
});
```
The group needs `position: relative`. The glider is styled by `.pill-glider`, and the checked option's own background is turned off while `.has-glider` is on the group.

**A panel that grows from its trigger:**
```js
Interactions.setOrigin(panel, Interactions.originToward(panel, trigger, 24)); // before opening
```
Then give the panel `transform-origin: var(--origin-x, 50%) var(--origin-y, 50%)` and a transition on `transform` and `opacity` that uses the tokens.

**A `position: fixed` popover next to a button:** display it first, then call `Interactions.placeAnchored(panel, button, { align: "end" })`. It sets `left`, `top`, `max-height` and the origin.

**A new duration:** add a `--motion-*` token next to the others. Also set it to `0ms` in the `prefers-reduced-motion` block, and read it with `Interactions.duration("--motion-…")`. A browser test checks that every token is between 150 and 260 ms and is zeroed under reduced motion.

## Mistakes that are easy to make

- **Layout thrashing.** Reading a size (`getBoundingClientRect`, `offsetWidth`) right after changing a style forces the browser to lay the page out again, and doing that in a loop makes the page stutter. Every helper here reads everything first and writes once. Keep it that way when you change them.
- **Transform-origin clipping.**
  - An origin far outside a panel makes it fly in from off screen. That's why `originToward` clamps.
  - A parent with `overflow: hidden` cuts off the start of a scale animation. Panels that scale live in the top layer (`<dialog>`) or are `position: fixed`.
- **Skeleton height jumps.**
  - A placeholder must be about the size of what replaces it, or the page jumps when the real content arrives.
  - The placeholders used to be 40–60 px shorter than real cards, so every row below jumped when the list arrived. `.skeleton-card` now has a three-line headline like most real cards, and a minimum height set to the measured typical card: 275 px, or 250 px on phones.
  - A browser test fails if a placeholder and a typical real card differ by more than 30 px. If you change the card design, measure again and update both numbers.
- **Search losing focus mid-click.** A button inside the field must not take focus when pressed (`mousedown` → `preventDefault()`). Collapsing on blur must also ignore a blur that happens mid-press. Otherwise the field shrinks under the pointer and the click lands on whatever slid into its place.
- **`[hidden]` losing to `display`.** A rule like `.notice-action { display: inline-flex }` beats the browser's own `[hidden] { display: none }`, so "hidden" buttons showed. `styles.css` now has `[hidden]:not([hidden="until-found"]) { display: none !important; }`, and tests check the computed `display` of things that should be hidden.
- **`parseFloat` and CSS units.** `getComputedStyle(el).getPropertyValue("--x")` returns the custom property's text as written, not pixels. `parseFloat("30rem")` is 30, not 480. Tokens that JavaScript reads as lengths are written in `px`.
- **`scrollbar-gutter: stable` and `vw`.**
  - In Chrome, a stable gutter changes what `vw` measures. The headings' font sizes use `vw`, so swapping the gutter out during the scroll lock resized them.
  - The scroll lock uses padding instead. Don't add `scrollbar-gutter` to `html` without checking the headings.
- **`100vw` includes a classic scrollbar.** Use `100%` on fixed elements. The Sunday Brief width is `min(400px, calc(100% - 24px))` for this reason.

## Testing motion

`tests/run_browser_tests.py` runs the test page in headless Chrome or Edge with **virtual time**: timers run as fast as possible instead of in real time. Two side effects:

- **CSS transitions and smooth scrolling don't advance.** The test page turns off transitions on the panels it measures (`loadSite` in `ui-tests.html`). The checks look at end states and at the custom properties that aim each motion (`--origin-x`, the glider's box and so on).
- **Animation frames run on the real clock, but timers don't.** A `requestAnimationFrame` callback could fire at a random later moment and disturb another check. The test page therefore runs frame callbacks on the timer clock, 16 ms later, which is the order a real browser would use.

To check the motion itself, open `http://localhost:8000/tests/ui-tests.html` in a normal browser, or use the site with your system's reduced-motion setting on and off.
