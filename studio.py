name: render
on:
  workflow_dispatch:
    inputs:
      idea:
        description: Topic
        required: true
      lang:
        default: en
      voice:
        default: guy
      stage:
        default: studio
      length:
        default: "45"
      hostcfg:
        default: "m,suit,2,2,short,1"
      mode:
        description: full, plan, render, ideas or preview
        default: full
      title:
        default: ""
      script:
        default: ""
      note:
        default: ""
      avoid:
        default: ""
jobs:
  render:
    runs-on: ubuntu-24.04
    timeout-minutes: 180
    steps:
      - uses: actions/checkout@v4
      - name: Install tools
        run: |
          sudo apt-get update
          sudo apt-get install -y ffmpeg fonts-dejavu-core
          pip install pillow edge-tts
      - name: Install Blender
        if: github.event.inputs.mode == 'full' || github.event.inputs.mode == 'render' || github.event.inputs.mode == 'preview'
        run: sudo apt-get install -y blender
      - name: Run studio
        env:
          IDEA: ${{ github.event.inputs.idea }}
          VLANG: ${{ github.event.inputs.lang }}
          VOICE: ${{ github.event.inputs.voice }}
          STAGE: ${{ github.event.inputs.stage }}
          LENGTH: ${{ github.event.inputs.length }}
          HOSTCFG: ${{ github.event.inputs.hostcfg }}
          MODE: ${{ github.event.inputs.mode }}
          TITLE: ${{ github.event.inputs.title }}
          SCRIPT: ${{ github.event.inputs.script }}
          NOTE: ${{ github.event.inputs.note }}
          AVOID: ${{ github.event.inputs.avoid }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
          GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: python studio.py
      - name: Send video
        if: hashFiles('out.mp4') != ''
        env:
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: |
          curl -s -F chat_id="$CHAT_ID" -F video=@out.mp4 -F "caption=<caption.txt" "https://api.telegram.org/bot$TELEGRAM_TOKEN/sendVideo"
      - name: Send host preview
        if: hashFiles('preview.jpg') != ''
        env:
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: |
          curl -s -F chat_id="$CHAT_ID" -F photo=@preview.jpg -F "caption=Your host preview" "https://api.telegram.org/bot$TELEGRAM_TOKEN/sendPhoto"
      - name: Report failure
        if: failure()
        env:
          TELEGRAM_TOKEN: ${{ secrets.TELEGRAM_TOKEN }}
          CHAT_ID: ${{ secrets.CHAT_ID }}
        run: |
          curl -s "https://api.telegram.org/bot$TELEGRAM_TOKEN/sendMessage" -d chat_id="$CHAT_ID" --data-urlencode "text=Production failed. Open the Actions tab on GitHub to see the error."
