"""Required saved captures. Missing files in a listed run must still fail verification."""

# The second device disconnected during the next trial. No partial block is
# a substitute for the complete 48-process experiment on either chip.
ONE_CHIP = {"ring", "consume", "contact", "copy"}


def recorded_chips(study):
    return ("m5",) if study in ONE_CHIP else ("m4", "m5")


if __name__ == "__main__":
    import sys

    print(" ".join(recorded_chips(sys.argv[1])))
