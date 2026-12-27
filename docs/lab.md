# From one pixel to a NAND gate

Open **build/Genesis.html** in the extracted archive. This exercise runs
entirely in the browser. It leaves an attached board alone.

For a repeatable example choose **Watch flight** on a fresh title screen.
At the end choose **Rewind**, drag the frame slider to the left end, then
press Page Up three times. Frame 02760 shows the carrier and its escorts.
Select **Display → Probe a pixel** to trace the carrier's blue core.

## Who drew the ship?

1. Use **Instruction engine**. Hold **Space** to launch and wait until the
   player ship is solid near the bottom of the screen.
2. In **Machine**, select **Display** and **Probe a pixel**. The computer
   freezes. Click a bright part of the ship. If you hit the sky, return
   to **Machine** and try another pixel.
3. In **Logic**, look at the **Colour mixer** and the object number. Try
   **Sprite fetch** to see the pattern address and texel. **TMDS lane**
   shows how the same point looks on a video wire.
4. Choose **Find drawing instruction**. The debugger moves back to the
   exact PUT that appended the position word. The instruction is about to
   execute. A holds the value it will send.
5. In **Source**, use **Call stack** to follow the BIOS sprite routine back
   to the Glimmer call in the game. Choosing a caller changes the highlight.
   The processor stays where you left it. **Follow PC** returns to PUT.
6. Press **Latest** to return to the point where you froze the computer.
   Press **F5** to fly again.

Why does the frame change when you jump to PUT? The program built this
display list on the back page. SHOW made it visible. At the PUT the screen
still showed the preceding picture. **Memory → Display list** lets you
trace either word of an object. Even two identical words have distinct
origins. The sky lives in ROM and has no PUT.

## Which store moved the ship?

Fly left for a moment. Press **F5** and select **Memory → Work RAM**. Pick
`pilot` under **Glimmer symbol**. The number is the ship's horizontal
coordinate. Choose **Trace stored bits** to watch the last store pass
through a word of NAND latches. The master accepts the input during Load.
The output changes during Transfer.

Back in **Memory**, choose **Trace read bus**. The two decimal row numbers
set up a read from the preceding word followed by a read from the selected
one. The initial bit is one that differs if possible. Under **Watched
signal**, choose **word line** to find the row enable, **cell bit** to read
the stored Q, or **read bit** to follow it through the column gates. Try
**Trace cell latch** to go directly to the same bit in the register.

For a longer transition, choose **Program ROM** and address **0000**.
Open **Trace read bus** and enter 16382 for **From row**, 0 for **To row**
and 0 for **Bit**. Both words end in 1. Try **Find pulse** to locate a
temporary change before the output settles. This separate diagnostic
read uses the current memory contents. It leaves the CPU address pins,
program and RAM unchanged.

Return to **Work RAM**, select `pilot` and choose **Find last write**.
You are now just before the store. Read A in **Machine → Processor** and compare it with the
value still in RAM. A repeated store can leave the word unchanged. To
break on the next visit, click its instruction address in **Source** and
press **F5**. Click the address again to remove the breakpoint.

## Follow a change through the processor

While paused, choose **Timed NAND** and step with **F7**. In **Logic**,
select **Arithmetic unit** and a bit of the sum. Drag across **Timing**
to see the input and output levels. Click a gate in the diagram or one of
the two input labels in the trace to follow that signal upstream. Pan and
zoom with the mouse. **Find pulse** locates a wire that switched more than
once in a single phase. If there was no pulse, try another instruction.

Each time unit is one ideal NAND delay. A gate's output follows its inputs
one unit later. Registers settle before fetch, then the settled addresses
select operands. See the [hardware reference](architecture.md) for the
model's limits. Switch back to **Instruction engine** to play at normal speed.

## Change the outcome

**Rewind** holds the last 600 completed frames and the current partial
frame, about ten seconds at 60 Hz. Use the frame slider for large jumps
and the step slider to land inside a frame. The arrow buttons move back
one frame or instruction. Inspecting the past is silent. **Latest** restores
the original position, including a partly filled back page.

**Run**, **Step** and **Frame** continue from the selected point, replacing
the later history. Try rewinding to just before a collision and steering
away. Earlier stores outside the retained history cannot be visited. Reset,
loading another cartridge or closing the page clears the recording.
