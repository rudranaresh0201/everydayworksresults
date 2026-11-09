# menus-and-shortcuts-without-hover — opening menus and finding shortcuts through accessibility

**Platforms:** macOS · Windows · Linux (X11 session)
**Language:** Rust (extend your clicking-without-the-mouse program)
**Time:** about 2 days in total (task times below)
**Kind:** Core
**Do this first:** `clicking-without-the-mouse`

---

## In one paragraph

People use menus constantly while demonstrating a task. They hover over a menu to make it drop down, then click an item. They press keyboard shortcuts like `Ctrl+S`. The accessibility API has **no way to hover**: there is no "the pointer is now over you" action. So the spec plans to replace "hover, then click" with "open this menu, choose this item" done entirely through accessibility. It also plans to replace a shortcut like `Cmd+S` with "the menu item that has this shortcut," found by reading the menus. On macOS this matters most: a step that cannot be done through accessibility cannot be automated on a Mac at all. You will test whether menus, context menus and dropdowns can be opened and used without the pointer, and whether shortcuts can be matched to menu items.

---

## Background: what you need to know first

### Kinds of menu

| Kind | Example | How a person opens it |
|---|---|---|
| **Menu bar menu** | File, Edit, View at the top of the window (or the top of the screen on macOS) | Click it, or hover once another menu is open |
| **Context menu** | The menu that appears when you right-click | Right-click |
| **Dropdown / combo box** | A "Category: Travel ▾" selector | Click it |
| **Toolbar button with a menu** | A button with a small ▾ arrow beside it | Click the arrow |
| **Hover menu** | Common on websites: the menu appears when the pointer rests over a heading | Hover |

### The accessibility actions for menus

| What | macOS | Windows UIA | Linux AT-SPI |
|---|---|---|---|
| Open a menu | `AXPress` on the menu bar item, or `AXShowMenu` on an element with a context menu | **ExpandCollapse** pattern: `Expand()` | `DoAction` (often named "click") on the menu |
| Choose an item | `AXPress` on the `AXMenuItem` | **Invoke** pattern on the menu item | `DoAction` on the menu item |
| Choose in a dropdown | `AXPress` the pop-up button, then the item; or set its value | ExpandCollapse + **SelectionItem** pattern: `Select()` | `Selection` interface |

### Keyboard shortcuts in the accessibility tree

Menu items often show their shortcut beside them ("Save ⌘S"). The accessibility tree may describe it too:

- **macOS:** `AXMenuItemCmdChar` (the key, e.g. `S`) and `AXMenuItemCmdModifiers` (a number encoding which of Cmd, Shift, Option and Control are held).
- **Windows:** the UIA `AcceleratorKey` property, a text string like `Ctrl+S`. There is also `AccessKey`, the underlined letter, like `Alt, F`.
- **Linux:** the AT-SPI `Action` interface's `GetKeyBinding`, which returns a text string.

If the product sees a person press `Cmd+S`, it can search the menus for an item whose shortcut is `Cmd+S`, and at run time press that item instead of faking a keystroke. That is the spec's "menu equivalent," the first rung of its `key_press` ladder.

### Why macOS is the strict case

On Windows and Linux, the product has a fallback: send fake input into an invisible second desktop or display that the user cannot see. **macOS has no such place.** So on a Mac, if a step has no accessibility path, it is simply "not automatable on this Mac." Every menu that can be driven through accessibility is a step that works on a Mac; every one that cannot is a step that fails there.

---

## What the spec says

From `teaching-pipeline.md`, section **"macOS: detecting when no groundable strategy exists"** (subsection "The actionability check," and the `key_press` ladder after it). From `replay-engine.md`, section **"Execution surfaces"** (the per-action table). From the open problem about hover in `gaps/architecture_gaps.md`:

1. **`hover`: "none exists — no accessibility action means 'the pointer is over you' — always fails."**
2. `menu_select` needs `AXPress` on the `AXMenuItem`. The table marks `slider_set` and `menu_select` as programmatic (S1) on every platform.
3. **The menu equivalent:** "Walk the frontmost application's menu bar accessibility tree and match each item's `AXMenuItemCmdChar` and `AXMenuItemCmdModifiers` against the recorded chord. A hit means the keystroke has a programmatic equivalent."
4. **Structural equivalents:** a bare `Return` means "press the window's default button" (`AXDefaultButton`); a bare `Tab` means "move focus" (write `AXFocused` on the next element).
5. The spec also states, as an open problem, that most hovers are really "the first half of a two-part gesture" (hover to open a menu, then click an item), and that "the same menu is directly addressable: `AXShowMenu` then `AXPress` on macOS, the `ExpandCollapse` and `Invoke` patterns on Windows UIA, `AT-SPI` actions on Linux."

### Why we are not sure all of this is true

Point 5 is the whole basis for a planned design change, and it has never been tried. Several things could break it:

- Menus that **only exist while open**: their items are not in the tree until the menu is shown.
- Context menus that **cannot be opened without a real right-click.**
- Menus drawn by the application itself rather than by the OS: common in Electron apps, LibreOffice, and custom toolkits.

Point 3 depends on shortcuts actually appearing in the tree. On Windows and Linux the shortcut is a free-text string, so matching it requires parsing text like `Ctrl+Shift+S`, possibly in a different language.

---

## The questions

- **Q1.** For each kind of menu, in each test app, on each OS: can you open it and choose an item through accessibility alone, with no pointer movement?
- **Q2.** Are a menu's items present in the tree before it is opened, or only after?
- **Q3.** Can you open a **context menu** (the right-click menu) without right-clicking?
- **Q4.** What fraction of menu items expose their keyboard shortcut in the tree? In what format? Could you match a pressed chord like `Ctrl+S` to the right item reliably?
- **Q5.** Does `Return` → default button, and `Tab` → move focus, work through accessibility?

---

## Test targets

Use these on every OS where they exist:

| Target | What to try |
|---|---|
| Editor's **File → Save As…** | menu bar menu |
| LibreOffice Calc **Format → Cells…** | menu bar menu in a non-native toolkit |
| Right-click on a file in the file manager → **Rename** | context menu |
| Right-click on a cell in LibreOffice Calc → **Insert…** | context menu, non-native toolkit |
| VS Code **File → Open Recent** (a submenu) | menu in an Electron app; submenu |
| Settings: any dropdown, for example display scaling or a theme choice | dropdown or combo box |
| `form.html` from `browsers-and-electron-apps`: the Category `<select>` | web dropdown |
| A website with a hover menu (many university or company websites have one) | hover menu |

---

## Tasks

### Task 1 — Read and inspect
Read the spec sections named above. Then, with the inspector tool, look at the File menu of your editor **closed** and then **open**. Are the items in the tree while it is closed? What actions does the menu bar item offer? What does a menu item show for its shortcut?

### Task 2 — Open and choose
Add a command to your program:

```
menu <app> <path...>      e.g.  menu TextEdit File "Save As…"
```

It walks the path through the tree, opening each level with the right action and pressing the last item. It records the pointer position before and after, and whether the expected result happened (the Save As dialog appeared, read from the tree).

Add a second command, `context <app> <role> <name>`, that tries to open the context menu of an element: `AXShowMenu` on macOS; on Windows, look for any pattern or approach that opens it (for example, setting focus and then using the keyboard's Menu key through accessibility, if there is a way); on Linux, look at the element's actions list.

### Task 3 — The target table
Try every target on every OS. For each, record:

- opened? (yes/no)
- item chosen? (yes/no)
- did the pointer move?
- was the menu's content in the tree before opening?
- which action or pattern worked

The hover menu on a website will probably fail. Record how, exactly, and whether the hidden menu's links are perhaps present in the tree anyway, just invisible. That is the spec's "hidden control layer" idea.

### Task 4 — Shortcuts
Write a program that walks every menu of the editor and of LibreOffice Calc (open each top-level menu in turn if you have to) and lists every item with its shortcut as the tree reports it. Then:

1. What percentage of items that **show** a shortcut on screen also **report** it in the tree?
2. Write a small function that takes a chord, for example `{modifiers: [Ctrl, Shift], key: "S"}`, and finds the matching item. Test it on 10 shortcuts per app. How many does it get right?
3. On macOS, decode the `AXMenuItemCmdModifiers` number: work out which bit means which modifier by comparing items whose shortcuts you can see.

### Task 5 — Return and Tab
In a dialog with an obvious default button (Save As), check whether the tree identifies it: `AXDefaultButton` on macOS, or a property or state on the others. Can you press it through accessibility? In a form with several fields, can you move focus to the next field through accessibility (`AXFocused` on macOS, `SetFocus` on Windows, `GrabFocus` on Linux)?

---

## What to record

In `findings.md`:

- **The target table:** target × OS → opened, chosen, pointer moved, items present before opening, method used.
- **Shortcut coverage:** app × OS → percentage of shown shortcuts present in the tree, the format, and your matcher's success rate.
- **The modifier bits** on macOS.
- **Return and Tab results.**
- Labelled findings on spec points 1–5. Point 5 is the important one: write plainly which menu kinds can replace a hover and which cannot.

## When you are done

- [ ] Every target tried on every OS where it exists.
- [ ] Shortcut listing done for two apps on every OS.
- [ ] Return and Tab tested.

## Traps and tips

- **Close menus after each test.** An open menu can trap focus and break the next test. Pressing Escape through accessibility may not exist, so you may need to click elsewhere by hand between tests.
- **On macOS the menu bar belongs to the frontmost app,** but you can still read and press the menu bar of a background app through its application element (`AXMenuBar` attribute). Check whether that works without bringing the app forward.
- **LibreOffice and VS Code draw their own menus** on some OSes. If the tree looks completely different from a native app's, that is the finding.
