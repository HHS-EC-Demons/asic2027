#!/bin/sh
# one run of our checks on a simulated board, by MicroPython and Tiny Tapeout's own library
# run.sh <board> <check, MHz to sweep to, stop, or all> [fault ...], env MICROPYTHON and SDK say where both lie
cd "$(dirname "$0")/../build"
BUILD=$PWD
RUN=$(mktemp -d)
cp programs.json cases.json cases.bin chip.py first.py ../sim/*.py "$RUN"
cp "$MICROPYTHON/ports/rp2/modules/rp2.py" "$SDK/src/config.ini" "$RUN"
cp -r "$SDK/src/ttboard" "$SDK/microcotb/src/microcotb" "$RUN"
cd "$RUN"
mkfifo to_board from_board
BOARD=$1 WHAT=$2
shift 2
[ "$WHAT" = all ] && WHAT=
"$BUILD/$BOARD" "$@" <to_board >from_board 2>board.txt &
"$MICROPYTHON/ports/unix/build-standard/micropython" -X heapsize=64M start.py $WHAT
END=$?
wait $! || END=2
cat board.txt
[ -n "$LOG" ] && cat first.log
exit $END
