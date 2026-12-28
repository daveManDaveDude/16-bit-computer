create_clock -name osc -period 37.037 [get_nets clocks.osc]
create_clock -name pixel -period 13.468 [get_nets clk]
create_clock -name debug -period 83.333 [get_nets scope.tck]
