cd "C:/Users/nakat/AppData/Local/Temp/claude/s/878418870347/scratchpad/gpu"
for cfg in "128 72" "256 144" "512 288"; do set -- $cfg
 for dev in cpu directml; do for r in 1 2; do
  /d/bvp_work/venv/Scripts/python.exe pre_torch.py plain --input-video testsrc2_30s.mp4 --profile recommended --width $1 --height $2 --device $dev --output pr.js 2>&1 | tail -1 | sed "s/^/${1}x${2} $dev run$r: /"
 done; done
done
