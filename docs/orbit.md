# Orbit BASIC

Open Beacon with Esc, choose Orbit BASIC and press Space. The interpreter
is a Glimmer application running on the G16. Its editor, source lines,
variables, parser and execution state reside in the same 8 KiB RAM as the
suspended game. The initial listing contains a ship animation. Type RUN
and press Enter, or tap both board buttons. Enter stops execution.

On the physical board, use **Keyboard and Mouse.cmd** or **FPGA Controller.cmd**
on the PC to type. With a pointer, click Run, Stop, Prev, Next, the
input strip for Enter, or the Beacon footer. Try the [calculation](input.md#try-a-calculation).
In the simulator, click the Orbit title bar to focus it. A paste into that
screen feeds ASCII characters one at a time, one per frame. Include a final
newline or press Enter to submit the last line.

## A moving ship

```basic
NEW
10 LET X=0
20 INK 1
30 SHIP 0,X,32
40 PRINT X
50 LET X=X+1
60 IF X<88 THEN 30
70 GOTO 10
RUN
```

## Editor

* Lines 1 through 99 execute in numerical order. Each input is at most 27
  characters including the number. A bare number deletes that line. A line
  entered again replaces its old contents. Backspace corrects an input.
* LIST goes to the beginning. LIST 50 starts the view at line 50. Left and
  Right page through four occupied lines at a time. NEW clears the program.
* RUN clears the 26 variables and starts the first line. Enter stops. Esc
  exits to Beacon. Edited lines survive app changes until reset or NEW.
* One statement executes per frame. Blank numbers are skipped. A jump to
  a missing number continues at the next occupied number. Running past the
  last line ends the program. Error numbers during execution refer to lines.

## Statements

| Form | Meaning |
| --- | --- |
| LET A=expr | Set any one of A through Z |
| PRINT expr | Show the last unsigned value in the result strip |
| GOTO 30 | Continue at or after a numbered line |
| IF A<20 THEN 30 | Conditional jump using <, = or > |
| WAIT 60 | Wait 60 additional frames |
| INK 7 | Select sprite palette 0–15 |
| SHIP 0,X,Y | Show sprite 0–63 at X 0–88 and Y 0–64 in the right viewport |
| END | Return to the prompt |

Expressions use unsigned 16-bit numbers, variables and @ for the three low
controller bits. Operators +, -, *, / and & work **left to right**. Use
intermediate variables to group calculations. Arithmetic wraps to one word.
Division by zero, invalid line numbers and out-of-range graphics coordinates
raise an error. This is a small custom dialect with one visible sprite,
decimal output and no file storage. Sundiver itself is compiled Glimmer.
