import argparse
from screen_xml import geometry, read_screen

parser = argparse.ArgumentParser(description="List exported HMI screen objects.")
parser.add_argument("screen")
screen, items = read_screen(parser.parse_args().screen)
for item in items:
    print(item["kind"], item["name"], *geometry(item["properties"]), " | ".join(item["text"]), sep="\t")
