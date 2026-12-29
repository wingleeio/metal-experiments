"""Required saved captures. Missing files in a listed run must still fail verification."""

# A partial block or an interrupted recording cannot be used as
# a substitute for a complete 48-process experiment.
ONE_CHIP = {"page", "composed", "lane", "merge", "shared"}


def recorded_chips(study):
    return ("m5",) if study in ONE_CHIP else ("m4", "m5")


if __name__ == "__main__":
    import sys

    print(" ".join(recorded_chips(sys.argv[1])))
