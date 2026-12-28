"""Pack the Tang Nano 20K HDMI outputs using Sipeed's actual bank supplies.

The schematic shows separate ME6211C33 supplies U4 and U11 for VCCO_4/5.
Sipeed sets IO_TYPE=LVDS25, DRIVE=3.5 and BANK_VCCIO=3.3. Apicula's
automatic choice for a bank with *only* differential outputs is 2.5.
Apply the board constraint in this build process only, never edit the tools.
"""
from pathlib import Path
import sys


def video_banks(banks):
    pairs={4:{29,33,39},5:{23}}
    if {i for i,b in banks.items() if b.has_true_lvds_outputs}!=set(pairs):
        raise ValueError("Expected the two Nano 20K HDMI banks")
    for i,xs in pairs.items():
        b=banks[i]
        pins={(pin.x,pin.y,pin.idx_str) for pin in b.bels}
        if (b.has_outputs or b.has_mipi or b.lvds_io_type!="LVDS25" or
                b.bank_vccio not in ("2.5","3.3") or
                pins!={(x,54,p) for x in xs for p in ("A","B")}):
            raise ValueError(f"Unexpected occupants or settings in HDMI bank {i}")
    for i in pairs:
        banks[i].force_bank_vccio("3.3")


def main():
    from apycula import gowin_pack as pack
    checked=[]

    class Tang20K(pack.GW2A_18C):
        def check_io_banks(self):
            super().check_io_banks()
            video_banks(self.io_banks)
            checked.append(tuple(self.io_banks[k].bank_vccio for k in (4,5)))

    work=Path("build/dock")
    old=pack.GW2A_18C
    args=sys.argv
    try:
        pack.GW2A_18C=Tang20K
        sys.argv=["gowin_pack","-d","GW2A-18C","--mspi_as_gpio",
                  "-o",str(work/"dock.fs"),str(work/"routed.json")]
        pack.main()
    finally:
        pack.GW2A_18C=old
        sys.argv=args
    if checked!=[("3.3","3.3")]:
        raise RuntimeError("Could not verify both HDMI bank constraints")
    print("Verified LVDS25 on banks 4 and 5 with BANK_VCCIO=3.3")


if __name__=="__main__":
    main()
