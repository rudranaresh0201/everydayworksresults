#!/bin/bash
cd /c/Users/Rudra/exp-win/whd
O=out/run
rm -f $O/winsta.jsonl $O/audio.jsonl
python run_windows.py $O winsta > out/winsta.log 2>&1; echo "winsta rc=$?"
python run_windows.py $O audio > out/audio.log 2>&1; echo "audio rc=$?"
python run_windows.py $O followup > out/followup.log 2>&1; echo "followup rc=$?"
python run_windows.py $O leakcheck notepad,paint,libreoffice,chrome,vscode,explorer,calc > out/leakcheck.log 2>&1; echo "leakcheck rc=$?"
echo chain-done
for s in winsta audio followup leakcheck; do echo "=========== $s"; cut -c1-340 out/$s.log | tail -70; done
