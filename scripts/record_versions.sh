#!/usr/bin/env bash
# W4-03: write versions.txt for both GreenPaddy environments.
# Run from the repo root in Git Bash on Windows:  bash scripts/record_versions.sh
#   Environment 1 (data and AI): Windows .venv, Python 3.13      -> requirements.txt
#   Environment 2 (contracts):   WSL Ubuntu ~/gp-chain, Python 3.12 -> requirements-chain.txt
# Ape 0.8.55 pins numpy<2 and needs a C compiler for safe-pysha3, so it cannot share
# the Windows Python 3.13 environment (numpy 2.5); Ape's docs recommend WSL on Windows.
set -u
cd "$(dirname "$0")/.."
{
echo "# GreenPaddy tool versions (W4-03)"
echo "# Recorded $(date +%d/%m/%Y) on the machine used for gas and timing runs."
echo
echo "## Machine"
powershell.exe -NoProfile -Command '$os=Get-CimInstance Win32_OperatingSystem; $c=Get-CimInstance Win32_Processor; "OS:  $($os.Caption) $($os.Version) (build $($os.BuildNumber), $($os.OSArchitecture))"; "CPU: $($c.Name.Trim()), $($c.NumberOfCores) cores / $($c.NumberOfLogicalProcessors) threads"; "RAM: {0:N1} GB" -f ($os.TotalVisibleMemorySize/1MB)' | tr -d '\r'
wsl.exe -e bash -lc 'echo "WSL: $(. /etc/os-release; echo $PRETTY_NAME), kernel $(uname -r), $(nproc) CPUs visible, $(free -g | awk "/Mem/{print \$2}") GB RAM visible"' | tr -d '\r'
echo
echo "## Environment 1: data and AI (Windows, .venv)  -> requirements.txt"
echo "\$ python --version"; .venv/Scripts/python.exe --version
echo "\$ pip freeze"; .venv/Scripts/python.exe -m pip freeze
echo
echo "## Environment 2: contracts and tests (WSL Ubuntu, ~/gp-chain)  -> requirements-chain.txt"
wsl.exe -e bash -lc 'source ~/gp-chain/bin/activate; export PATH="$HOME/.foundry/bin:$PATH"
echo "\$ python --version"; python --version
echo "\$ vyper --version"; vyper --version
echo "\$ ape --version"; ape --version
echo "\$ ape plugins list"; ape plugins list
echo "\$ anvil --version"; anvil --version 2>/dev/null || echo "NOT INSTALLED YET (install Foundry with foundryup, then re-run this script)"
echo "\$ pip freeze"; pip freeze' | tr -d '\r'
} > versions.txt 2>&1
echo "wrote versions.txt ($(wc -l < versions.txt) lines)"
