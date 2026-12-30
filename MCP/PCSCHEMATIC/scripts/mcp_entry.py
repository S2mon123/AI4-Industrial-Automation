"""Relocatable local plugin entry; never writes a shared host configuration."""
import argparse,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from start_mcp import create_server

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config');args=parser.parse_args()
    explicit=args.config or os.environ.get('PCSCHEMATIC_CONFIG');local=ROOT/'local.json'
    configuration=str(Path(explicit).resolve()) if explicit else str(local) if local.is_file() else None
    app,_=create_server(configuration);app.run(transport='stdio')

if __name__=='__main__':main()
