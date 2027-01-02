# Ten minutes with our chip

Stops 1 to 5 run in a browser, where our page simulates our own source.

1. Draw a number at https://asic2027.netlify.app and press Send. One copy of a program stands for each number, dots of your drawing remove wrong copies, and our chip answers with whichever is left.
2. Open https://asic2027.netlify.app/lab.html#kind=clock&scl=2&sda=0, where a recording of a real clock plays to our chip and nobody tells our chip what each wire is. Our chip finds I2C with a clock on wire 2 and data on wire 0, then reads 14:05:53 on September 7, 2020. A list below holds a reason for each guess which ended.
3. Press Open file there and choose a recording of your own, saved as .sr, .vcd or .csv. Your file stays in your browser.
4. Open https://asic2027.netlify.app/lab.html#view=invent, press Random and then Run. Our page makes up a protocol in a few lines, our compiler turns this text into a program for each side, and two of our chips talk. Flip a bit damages a message, and our page tells which side noticed. Now press Learn by ear. Two strangers speak your protocol, our chip only listens, and a program writes down what was heard, without your text. Replace chip A then lets our chip speak from these learned lines with a chip which has yours.
5. Open https://asic2027.netlify.app/lab.html#view=programs&pair=UART and press Run. Chip A sends hello and chip B hears hello, each with a program of 10 instructions. Now change 521 into 100 in line 2 of chip A and press Run again, and chip B hears one wrong byte. Make this change in chip B too, and hello arrives after 0.12 ms in place of 0.47. A list there holds 105 such talks, and both programs of each are open to edit.
6. Run one test on your own computer. This took 24 s on a [fresh machine of GitHub](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52682714655), installation included.

```
sudo apt-get install -y iverilog
pip install -r test/requirements.txt
cd test && make -B COCOTB_TEST_MODULES=test_hx711
```

| To learn | Read |
|---|---|
| how to write a program with its test, and what each instruction does | [assembler.md](assembler.md), [isa.md](isa.md) |
| how often a guess is right, on devices drawn by a public lottery and on recordings of strangers | [signals.md](signals.md) |
| what real FPGA boards showed, with each check which failed | [board.md](board.md) |
| why a guess with rivals never reaches a pin, with a proof and bugs planted against this proof | [architecture.md](architecture.md) |
| how we handled protocols we had never seen | [protocols.md](protocols.md), [invented.md](invented.md) |
| how our chip learned 945 of 1,000 languages by listening alone, and 946 of 1,000 others on real boards | [learn.md](learn.md) |
| what went wrong, and what found each mistake | [mistakes.md](mistakes.md) |
