#!/bin/sh
# one run of our checks on a simulated board, by MicroPython and Tiny Tapeout's own library
# run.sh <board> <check, MHz to sweep to, stop, or all> [fault ...], env MICROPYTHON and SDK say where both lie
# run.sh <board> small fpga hat runs small.py on a copy with 2 threads, beside a Raspberry Pi as at fpgas.online
# with TAPES=<full path of a folder> it runs record.py and keeps its tapes there
cd "$(dirname "$0")/../build"
BUILD=$PWD
RUN=$(mktemp -d)
cp ./*.py ./*.json ./*.bin ../sim/*.py "$RUN"
cp "$MICROPYTHON/ports/rp2/modules/rp2.py" "$SDK/src/config.ini" "$RUN"
cp -r "$SDK/src/ttboard" "$SDK/microcotb/src/microcotb" "$RUN"
cd "$RUN"
mkfifo to_board from_board
BOARD=$1 WHAT=$2
shift 2
SCRIPT=start.py
[ -n "$TAPES" ] && SCRIPT=record.py
[ "$WHAT" = small ] && SCRIPT=start_small.py WHAT=
[ "$WHAT" = all ] && WHAT=
"$BUILD/$BOARD" "$@" <to_board >from_board 2>board.txt &
"$MICROPYTHON/ports/unix/build-standard/micropython" -X heapsize=64M $SCRIPT $WHAT
END=$?
wait $! || END=2
cat board.txt
[ -n "$LOG" ] && cat first.log
[ -n "$TAPES" ] && cp ./*.tape "$TAPES"
exit $END
