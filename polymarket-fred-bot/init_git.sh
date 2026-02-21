#!/bin/bash

# Run this once to initialize git and push to GitHub

# Usage: bash init_git.sh YOUR_GITHUB_USERNAME

set -e

USERNAME=${1:-"YOUR_USERNAME"}
REPO="polymarket-fred-bot"

echo "Initializing git repo for $USERNAME/$REPO..."

git init
git add .
git commit -m "Initial commit: Polymarket Bond Bot with dashboard"

echo ""
echo "Now create a new repo on GitHub:"
echo "  1. Go to https://github.com/new"
echo "  2. Name it: $REPO"
echo "  3. Keep it PUBLIC (so Fred can clone it)"
echo "  4. Do NOT initialize with README (we already have one)"
echo ""
echo "Then run:"
echo "  git remote add origin https://github.com/$USERNAME/$REPO.git"
echo "  git branch -M main"
echo "  git push -u origin main"
echo ""
echo "Your repo will be at: https://github.com/$USERNAME/$REPO"
