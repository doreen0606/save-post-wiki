"""Compatibility entry point for the original evaluation command."""
import runpy

if __name__ == '__main__':
    runpy.run_module('scripts.evaluation.eval_pairs',run_name='__main__')
