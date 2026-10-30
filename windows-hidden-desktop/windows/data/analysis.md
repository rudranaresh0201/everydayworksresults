## launch table

| App | Launcher exit | Hidden desktop | User's desktop | n |
|---|---|---|---|---|
| notepad | ['None'] | 5 | 0 | 5 |
| calc | ['0'] | 0 | 5 | 5 |
| paint | ['None'] | 5 | 0 | 5 |
| libreoffice | ['None'] | 5 | 0 | 5 |
| chrome | ['None'] | 5 | 0 | 5 |
| explorer | ['1'] | 3 | 0 | 3 |
| explorer-separate | ['1'] | 3 | 0 | 3 |
| vscode | ['None'] | 5 | 0 | 5 |

## capture: thread context, n=3 (wgc 2), first picture's sigma

| App | wgc | printfull | print | windc | clientdc | wmprint | deskdc |
|---|---|---|---|---|---|---|---|
| testwin-gdi | 0/2 | 3/3 σ52.07 | 3/3 σ31.02 | 3/3 σ31.11 | 3/3 σ41.6 | 3/3 σ0.0 | 0/3 |
| testwin-flip | 0/2 | 3/3 σ51.87 | 3/3 σ0.0 | 0/3 | 0/3 | 3/3 σ0.0 | 0/3 |
| notepad | 0/2 | 3/3 σ10.1 | 3/3 σ100.65 | 3/3 σ100.65 | 3/3 σ101.47 | 3/3 σ0.0 | 0/3 |
| paint | 0/2 | 3/3 σ11.42 | 3/3 σ0.0 | 0/3 | 0/3 | 3/3 σ0.0 | 0/3 |
| libreoffice | 0/2 | 3/3 σ39.99 | 3/3 σ23.97 | 3/3 σ23.97 | 3/3 σ63.82 | 3/3 σ0.0 | 0/3 |
| chrome | 0/2 | 3/3 σ69.68 | 3/3 σ0.0 | 0/3 | 0/3 | 3/3 σ0.0 | 0/3 |
| vscode | 0/2 | 3/3 σ22.62 | 3/3 σ0.0 | 0/3 | 0/3 | 3/3 σ0.0 | 0/3 |
| explorer | 0/2 | 3/3 σ12.66 | 3/3 σ106.91 | 3/3 σ106.91 | 3/3 σ108.31 | 3/3 σ0.0 | 0/3 |

### same, by context: printfull ok count

thread 24 / 24 ['']
thread wgc 0 / 16 ['session: The group or resource is not in the correct state to perform the requested operation. (0x80'] ['item_ok item_size=0x0']
proc 24 / 24 ['']
proc wgc 0 / 16 ['session: The group or resource is not in the correct state to perform the requested operation. (0x80'] ['item_ok item_size=0x0']
default 0 / 24 ['Invalid window handle. (0x80070578)']
default wgc 0 / 16 ['session: The group or resource is not in the correct state to perform the requested operation. (0x80'] ['item_ok item_size=0x0']

## numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Window appears on the hidden desktop: notepad | A-win | 4 | 392.4 | 370.5 | 478.6 | 370.5 | 478.6 | ms |
| Window appears on the hidden desktop: paint | A-win | 4 | 545.2 | 517.3 | 570.8 | 517.3 | 570.8 | ms |
| Window appears on the hidden desktop: libreoffice | A-win | 4 | 2843.1 | 2761.2 | 3045.6 | 2761.2 | 3045.6 | ms |
| Window appears on the hidden desktop: chrome | A-win | 4 | 533.3 | 529.1 | 556.1 | 529.1 | 556.1 | ms |
| Window appears on the hidden desktop: explorer | A-win | 2 | 471.2 | 459.4 | 483.0 | 459.4 | 483.0 | ms |
| Window appears on the hidden desktop: explorer-separate | A-win | 2 | 491.5 | 487.9 | 495.1 | 487.9 | 495.1 | ms |
| Window appears on the hidden desktop: vscode | A-win | 4 | 2769.2 | 2631.9 | 2873.0 | 2631.9 | 2873.0 | ms |
| First non-degenerate PrintWindow frame, from spawn: notepad | A-win | 4 | 884.5 | 793.2 | 927.2 | 793.2 | 927.2 | ms |
| First non-degenerate PrintWindow frame, from spawn: paint | A-win | 4 | 1285.5 | 1215.6 | 1355.0 | 1215.6 | 1355.0 | ms |
| First non-degenerate PrintWindow frame, from spawn: libreoffice | A-win | 4 | 1548.8 | 1537.2 | 1594.7 | 1537.2 | 1594.7 | ms |
| First non-degenerate PrintWindow frame, from spawn: chrome | A-win | 4 | 1063.1 | 1018.9 | 1111.9 | 1018.9 | 1111.9 | ms |
| First non-degenerate PrintWindow frame, from spawn: vscode | A-win | 4 | 4570.8 | 4462.5 | 4586.5 | 4462.5 | 4586.5 | ms |
| First non-degenerate PrintWindow frame, from spawn: explorer | A-win | 4 | 1016.6 | 991.6 | 1043.9 | 991.6 | 1043.9 | ms |
| PrintWindow full content, one capture: testwin-gdi | A-win | 3 | 18.4 | 15.8 | 24.5 | 15.8 | 24.5 | ms |
| PrintWindow full content, one capture: testwin-flip | A-win | 3 | 29.2 | 19.8 | 30.8 | 19.8 | 30.8 | ms |
| PrintWindow full content, one capture: notepad | A-win | 3 | 28.0 | 22.7 | 52.6 | 22.7 | 52.6 | ms |
| PrintWindow full content, one capture: paint | A-win | 3 | 35.2 | 31.6 | 38.1 | 31.6 | 38.1 | ms |
| PrintWindow full content, one capture: libreoffice | A-win | 3 | 22.0 | 21.4 | 29.1 | 21.4 | 29.1 | ms |
| PrintWindow full content, one capture: chrome | A-win | 3 | 32.8 | 18.5 | 34.5 | 18.5 | 34.5 | ms |
| PrintWindow full content, one capture: vscode | A-win | 3 | 33.5 | 33.3 | 42.2 | 33.3 | 42.2 | ms |
| PrintWindow full content, one capture: explorer | A-win | 3 | 66.1 | 38.7 | 70.5 | 38.7 | 70.5 | ms |
| UIA whole-tree read, attached thread: notepad (68 nodes) | A-win | 10 | 62.5 | 60.4 | 66.9 | 60.1 | 67.1 | ms |
| UIA SetValue, hidden desktop: notepad | A-win | 13 | 2010.0 | 2000.6 | 2042.5 | 1997.3 | 2044.2 | ms |
| UIA whole-tree read, attached thread: paint (232 nodes) | A-win | 10 | 197.2 | 177.3 | 214.5 | 173.4 | 215.5 | ms |
| UIA whole-tree read, attached thread: libreoffice (198 nodes) | A-win | 10 | 264.2 | 259.3 | 265.9 | 257.1 | 267.7 | ms |
| UIA SetValue, hidden desktop: libreoffice | A-win | 13 | 2018.2 | 2010.2 | 2022.5 | 2010.1 | 2049.4 | ms |
| UIA whole-tree read, attached thread: chrome (195 nodes) | A-win | 10 | 142.7 | 124.2 | 171.6 | 113.4 | 172.7 | ms |
| UIA SetValue, hidden desktop: chrome | A-win | 13 | 2007.8 | 2000.3 | 2013.7 | 1999.2 | 2014.7 | ms |
| UIA whole-tree read, attached thread: vscode (245 nodes) | A-win | 10 | 172.6 | 160.4 | 239.1 | 157.3 | 319.8 | ms |
| UIA whole-tree read, attached thread: explorer-separate (183 nodes) | A-win | 10 | 204.2 | 199.3 | 233.0 | 196.8 | 253.6 | ms |
| UIA SetValue, user's desktop: notepad | A-win | 5 | 1.9 | 1.8 | 21.8 | 1.8 | 21.8 | ms |
| UIA Expand on the File menu, hidden: notepad | A-win | 5 | 2012.9 | 2009.3 | 2058.5 | 2009.3 | 2058.5 | ms |
| UIA Expand on the File menu, default: notepad | A-win | 5 | 3.4 | 2.1 | 75.7 | 2.1 | 75.7 | ms |
| UIA Expand on the File menu, hidden: libreoffice | A-win | 5 | 2057.9 | 2039.9 | 2842.5 | 2039.9 | 2842.5 | ms |
| UIA Expand on the File menu, default: libreoffice | A-win | 5 | 51.4 | 40.5 | 424.9 | 40.5 | 424.9 | ms |

## uia results

notepad thread dump ok 11 / 11 | set readback 10 / 10 [] | press [(True, 'ExpandCollapse', 54, 111, True)]
notepad proc dump ok 3 / 3 | set readback 3 / 3 [] | press [(True, 'ExpandCollapse', 54, 111, True)]
notepad default dump ok 0 / 1 | set readback 0 / 3 ['0x80040201'] | press [(False, None, None, None, False)]
paint thread dump ok 11 / 11 | set readback 0 / 0 [] | press [(True, 'ExpandCollapse', 230, 284, True)]
paint proc dump ok 3 / 3 | set readback 0 / 0 [] | press [(True, 'ExpandCollapse', 230, 284, True)]
paint default dump ok 0 / 1 | set readback 0 / 0 [] | press [(False, None, None, None, False)]
libreoffice thread dump ok 11 / 11 | set readback 10 / 10 [] | press [(True, 'ExpandCollapse', 192, 232, True)]
libreoffice proc dump ok 3 / 3 | set readback 3 / 3 [] | press [(True, 'ExpandCollapse', 192, 232, True)]
libreoffice default dump ok 0 / 1 | set readback 0 / 3 ['0x80040201'] | press [(False, None, None, None, True)]
chrome thread dump ok 11 / 11 | set readback 10 / 10 [] | press [(True, 'Invoke', 80, 195, None)]
chrome proc dump ok 3 / 3 | set readback 3 / 3 [] | press []
chrome default dump ok 0 / 1 | set readback 0 / 3 ['0x80040201'] | press []
vscode thread dump ok 11 / 11 | set readback 0 / 10 ['0x80131509'] | press [(True, 'ExpandCollapse', 231, 326, True)]
vscode proc dump ok 3 / 3 | set readback 0 / 3 ['0x80131509'] | press [(True, 'ExpandCollapse', 231, 326, True)]
vscode default dump ok 0 / 1 | set readback 0 / 3 ['0x80040201'] | press [(False, None, None, None, False)]
explorer-separate thread dump ok 11 / 11 | set readback 0 / 0 [] | press [(False, None, None, None, False)]
explorer-separate proc dump ok 3 / 3 | set readback 0 / 0 [] | press [(False, None, None, None, False)]
explorer-separate default dump ok 0 / 1 | set readback 0 / 0 [] | press [(False, None, None, None, False)]

## post

('testwin', 'thread', None, 'WM_CHAR') 10/10
('testwin', 'default', None, 'WM_CHAR') 10/10
('notepad', 'thread', 'RichEditD2DPT', 'WM_CHAR') 10/10
('notepad', 'thread', 'top', 'WM_CHAR') 0/10
('notepad', 'default', 'RichEditD2DPT', 'WM_CHAR') 10/10
('notepad', 'default', 'top', 'WM_CHAR') 0/10
('libreoffice', 'thread', 'top', 'WM_CHAR') 0/5
('libreoffice', 'thread', 'top', 'KEYDOWN+CHAR+KEYUP') 0/5
('chrome', 'thread', 'top', 'WM_CHAR') 10/10
('chrome', 'thread', 'top', 'KEYDOWN+CHAR+KEYUP') 2/10
('chrome', 'thread', 'render', 'WM_CHAR') 10/10
('chrome', 'thread', 'render', 'KEYDOWN+CHAR+KEYUP') 2/10
('chrome', 'default', 'top', 'WM_CHAR') 10/10
('chrome', 'default', 'top', 'KEYDOWN+CHAR+KEYUP') 1/10
('chrome', 'default', 'render', 'WM_CHAR') 10/10
('chrome', 'default', 'render', 'KEYDOWN+CHAR+KEYUP') 6/10
('vscode', 'thread', 'top', 'WM_CHAR') 10/10
('vscode', 'thread', 'top', 'KEYDOWN+CHAR+KEYUP') 2/10
('vscode', 'thread', 'render', 'WM_CHAR') 10/10
('vscode', 'thread', 'render', 'KEYDOWN+CHAR+KEYUP') 0/10
('vscode', 'default', 'top', 'WM_CHAR') 10/10
('vscode', 'default', 'top', 'KEYDOWN+CHAR+KEYUP') 5/10
('vscode', 'default', 'render', 'WM_CHAR') 10/10
('vscode', 'default', 'render', 'KEYDOWN+CHAR+KEYUP') 6/10

## sendinput

default n 10 SendInput returned [16] err [0] hook saw 80 catcher 10 testwin 0 notepad 0
default mouse moved 3 / 3 [0]
thread n 10 SendInput returned [0] err [5] hook saw 0 catcher 0 testwin 0 notepad 0
thread mouse moved 0 / 3 [5]
proc n 10 SendInput returned [0] err [5] hook saw 0 catcher 0 testwin 0 notepad 0
proc mouse moved 0 / 3 [5]
[{'aborted': None, 'real_keys': 0}]

## clip

{'kind': 'atom', 'add': [{'ok': True, 'desk': 'Default', 'atom': 49377}], 'find': [{'ok': True, 'desk': 'HabitHidden', 'atom': 49377}]}
('default', 'thread') 10 / 10
('default', 'proc') 10 / 10
('thread', 'default') 10 / 10
('proc', 'default') 10 / 10
('thread', 'proc') 10 / 10

## handoff

('notepad', 'standin') exits ['None'] new on first [0, 0, 0] new on hidden [1, 1, 1]
('chrome', 'standin') exits ['21'] new on first [0, 0, 0] new on hidden [0, 0, 0]
('vscode', 'standin') exits ['0'] new on first [1, 1, 1] new on hidden [0, 0, 0]
('libreoffice', 'standin') exits ['0'] new on first [1, 1, 1] new on hidden [0, 0, 0]
('paint', 'standin') exits ['None'] new on first [0, 0, 0] new on hidden [1, 1, 1]
('notepad', 'real-default') exits ['None'] new on first [0, 0, 0] new on hidden [1, 1, 1]
('chrome', 'real-default') exits ['21'] new on first [0, 0, 0] new on hidden [0, 0, 0]

## leakcheck

notepad n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
paint n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
libreoffice n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
chrome n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
vscode n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
explorer n 3 where ['hidden'] new-process events on user's desktop [0, 0, 0] foreground changes [0, 0, 0] taskbar [(64, 64), (64, 64), (64, 64)]
calc n 3 where ['default'] new-process events on user's desktop [4, 4, 4] foreground changes [1, 1, 1] taskbar [(64, 66), (64, 66), (64, 66)]
