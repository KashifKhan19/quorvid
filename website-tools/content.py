"""Copy for the SEO landing pages and guides. Every statement here describes something Quorvid really does
(checked against the code) -- no invented numbers, rankings, reviews or user counts. Edit here, then run build.py."""

HOME = ("Home", "")

PAGES = [
    # ------------------------------------------------------------------------------------------------ text to video
    dict(
        slug="text-to-video",
        title="Text to Video Generator: Script to Narrated Video | Quorvid",
        description="Type a topic or paste a script and Quorvid writes the narration, adds a voiceover, finds visuals and burns in captions. Try it with free credits.",
        h1="Text to video: turn a topic or a script into a finished video",
        eyebrow="Text to video",
        lead="Give Quorvid an idea or a script you already wrote. It builds the narration, the voiceover, matching visuals and word-by-word captions, then hands you a finished video file.",
        body="""
      <h2>What you get</h2>
      <p>A text to video tool should save you the boring parts. With Quorvid you don't open a timeline or line up clips by hand. You describe the video, choose a few settings, and the whole pipeline runs for you: script, voice, visuals, captions and background music, all rendered into one MP4.</p>

      <h2>How it works</h2>
      <ol>
        <li><strong>Describe it.</strong> Type a topic, a question or a story premise, or paste a script you wrote yourself.</li>
        <li><strong>Pick the look.</strong> Choose a video type (explainer, history, story, motivational, listicle, news and more), a shape (9:16, 16:9 or 1:1) and a voice.</li>
        <li><strong>Generate.</strong> Quorvid writes or splits the script into scenes, voices each scene, finds a visual for it and renders everything together with captions.</li>
        <li><strong>Download.</strong> Save the MP4, plus subtitle files (.srt and .vtt) if you want to upload captions separately.</li>
      </ol>

      <h2>Two ways to start</h2>
      <p><strong>Write for me.</strong> Enter a topic and an AI writer drafts a structured narration with a hook in the first sentence. You choose the target length.</p>
      <p><strong>I have a script.</strong> Paste your own text. Quorvid keeps your wording, splits it into scenes by paragraph and builds the voice, visuals and captions around it. This is the better choice when accuracy matters, because you decide every sentence.</p>

      <h2>Control the result</h2>
      <ul>
        <li><strong>Voice:</strong> free standard voices, or premium voices at a higher quality.</li>
        <li><strong>Visuals:</strong> stock footage and photos, AI-generated images, or AI video clips. You can also upload your own pictures and have the video built around them.</li>
        <li><strong>Captions:</strong> three styles (bold karaoke-style, minimal, classic), timed word by word.</li>
        <li><strong>Music:</strong> generated background music in several moods, mixed under the voice.</li>
        <li><strong>Templates and brand kits:</strong> transition style, your logo and an outro, saved once and reused.</li>
        <li><strong>Extra sizes:</strong> render the same video in more than one aspect ratio in a single job.</li>
      </ul>

      <h2>What it costs</h2>
      <p>You pay with credits, not a subscription. A video with a standard voice and stock footage is 2 credits, and every account also gets 10 free credits each day for the tools that cost us almost nothing to run. Premium voices and AI images add to the price, and the exact cost is shown before you press the button. See <a href="/#pricing">the pricing section</a> for the full list.</p>

      <h2>Good to know</h2>
      <p>AI writes quickly but can make mistakes, so read the script before you publish, especially for facts, names and dates. Visuals are matched to each scene automatically, and you can regenerate with different settings if a result isn't right.</p>
""",
        faq=[
            ("Do I need editing skills?", "No. There is no timeline to edit. You choose a topic or script and a few settings, and Quorvid assembles the video."),
            ("Can I use my own script?", "Yes. Paste it in and Quorvid keeps your wording, then adds the voice, visuals and captions."),
            ("How long can the video be?", "You choose the target length when Quorvid writes the script. Pasted scripts can be longer, and longer videos cost more credits when a premium voice is used."),
            ("Does it add captions?", "Yes. Captions are timed word by word and burned into the video, and you can also download .srt and .vtt subtitle files."),
        ],
        related=["faceless-video-generator", "youtube-shorts-generator", "ai-voiceover-generator"],
    ),
    # ------------------------------------------------------------------------------------------------ faceless
    dict(
        slug="faceless-video-generator",
        title="Faceless Video Generator for YouTube and Shorts | Quorvid",
        description="Make faceless videos without a camera, mic or editing software. Quorvid writes, narrates and captions them for you. Free credits to start.",
        h1="Faceless video generator for channels that never show a face",
        eyebrow="Faceless videos",
        lead="Run a channel without filming yourself. Quorvid turns a topic into a narrated video with stock footage, AI images and captions, so the work is choosing ideas, not editing.",
        body="""
      <h2>Built for faceless formats</h2>
      <p>Faceless channels usually follow a few repeatable formats. Quorvid has a video type for each, which changes how the script is written and which voice and music suit it:</p>
      <ul>
        <li>Explainers and history videos</li>
        <li>Stories and motivational clips</li>
        <li>Listicles ("5 things you didn't know about...")</li>
        <li>News-style summaries</li>
        <li>Movie explainers and game lore</li>
        <li>Cartoon-style narration</li>
      </ul>

      <h2>No camera, no microphone</h2>
      <p>The narration comes from a voice you pick, so you never record yourself. The visuals come from stock footage and photos, AI-generated images, or your own uploaded pictures. Captions are generated from the narration, which keeps videos watchable with the sound off.</p>

      <h2>Stay consistent across videos</h2>
      <p>A channel works when its videos look related. Two features help:</p>
      <ul>
        <li><strong>Brand kits</strong> store your logo, outro, preferred voice, music style and caption style, then apply them to every new video.</li>
        <li><strong>Recipes</strong> save a full set of settings (type, shape, voice, visuals, captions) so a new video is one click away.</li>
      </ul>

      <h2>Make a batch at once</h2>
      <p>Paste a list of topics and queue up to 50 videos in one go, then download the finished set as a ZIP. It is the quickest way to prepare a week or a month of content. See the <a href="/bulk-video-generator/">bulk video generator</a>.</p>

      <h2>Titles, descriptions and hashtags</h2>
      <p>Each video can come with a small SEO pack: three title options, a description and hashtags, written from the script.</p>

      <h2>Make it original</h2>
      <p>Platforms reward videos that add something of their own, and they can limit videos that are mass-produced with no original input. Use Quorvid to remove the production work, but bring your own angle: pick topics you understand, write or edit the script, and check every fact. Read the current rules of the platform you publish on.</p>
""",
        faq=[
            ("Is a faceless channel allowed on YouTube?", "Showing your face is not required. What matters is that your content is original and follows the platform's rules, so read YouTube's current policies before you monetise."),
            ("Where do the visuals come from?", "From free stock libraries, from AI image generation, or from pictures you upload. Check each source's licence for your use."),
            ("Can I keep one voice and style for the whole channel?", "Yes. Save it in a brand kit or a recipe and every new video starts from the same settings."),
            ("How much does a video cost?", "A stock-footage video with a standard voice is 2 credits, and you get 10 free credits every day. Premium voices and AI images cost more, and the price is shown before you generate."),
        ],
        related=["text-to-video", "bulk-video-generator", "youtube-shorts-generator", "guides/how-to-start-a-faceless-youtube-channel"],
    ),
    # ------------------------------------------------------------------------------------------------ shorts
    dict(
        slug="youtube-shorts-generator",
        title="YouTube Shorts Generator: Vertical Videos with Captions | Quorvid",
        description="Create 9:16 videos for YouTube Shorts, Reels and TikTok from a topic or script, with a hook, a voiceover, visuals and word-by-word captions.",
        h1="YouTube Shorts generator: vertical videos with captions built in",
        eyebrow="Shorts, Reels and TikTok",
        lead="Short-form video lives or dies on the first few seconds and on being easy to watch with no sound. Quorvid builds vertical videos with a hook, a voice and bold captions timed to every word.",
        body="""
      <h2>Made for vertical</h2>
      <p>Choose the 9:16 shape and Quorvid frames every scene for a phone screen, including face-aware cropping for stock footage. Need the same video elsewhere? Add 16:9 or 1:1 under "Also export as" and get all versions from one job.</p>

      <h2>A hook in the first sentence</h2>
      <p>When Quorvid writes the script it is told to open with a hook and to use short, spoken-style sentences, which suits Shorts. If you prefer your own wording, paste your script and it will keep it. Our guide on <a href="/guides/how-to-write-a-youtube-shorts-script/">writing a Shorts script</a> shows a simple structure to follow.</p>

      <h2>Captions people can read at a glance</h2>
      <ul>
        <li><strong>Bold:</strong> large karaoke-style text that highlights each word as it is spoken.</li>
        <li><strong>Minimal:</strong> smaller text with a thin outline for a cleaner look.</li>
        <li><strong>Classic:</strong> a plain subtitle bar with no per-word highlight.</li>
      </ul>
      <p>Captions are burned into the video, and you can also download .srt and .vtt files.</p>

      <h2>Voice, visuals and music</h2>
      <p>Pick a free standard voice or a premium one, let Quorvid choose stock footage and photos or switch to AI images, and add generated background music that sits under the narration. Everything is rendered into one MP4 ready to upload.</p>

      <h2>Already have a long video?</h2>
      <p>Use <a href="/long-video-to-shorts/">Shorts from video</a> to cut a long recording into several vertical clips instead of writing new scripts.</p>

      <h2>Keep it within each platform's limits</h2>
      <p>Maximum Shorts length and format rules change from time to time, so check the current limit on YouTube, Instagram and TikTok before you publish. In Quorvid you set the target length yourself.</p>
""",
        faq=[
            ("What size are the videos?", "Choose 9:16 for vertical Shorts, Reels and TikTok, 16:9 for widescreen, or 1:1 for square posts. You can render extra shapes from the same job."),
            ("Are captions included?", "Yes. They are timed word by word and burned into the video, with three styles to choose from."),
            ("Can I make many Shorts at once?", "Yes. The bulk generator queues up to 50 videos from a list of topics or scripts."),
            ("Is there a watermark?", "Quorvid does not force a Quorvid watermark. You can add your own logo through a brand kit."),
        ],
        related=["long-video-to-shorts", "bulk-video-generator", "guides/how-to-write-a-youtube-shorts-script", "guides/how-to-add-captions-to-videos"],
    ),
    # ------------------------------------------------------------------------------------------------ urdu
    dict(
        slug="urdu-video-generator",
        title="Urdu Video Generator: Urdu Voiceover and Captions | Quorvid",
        description="Make videos with Urdu narration and correctly shaped right-to-left captions. Paste an Urdu script and Quorvid does the voice, visuals and subtitles.",
        h1="Urdu video generator with narration and right-to-left captions",
        eyebrow="Urdu text to video",
        lead="Most video tools are built for English first. Quorvid supports Urdu voices and renders Urdu captions right to left with properly joined letters, so a finished video looks right.",
        body="""
      <h2>Urdu voices, free</h2>
      <p>Choose the standard voice option and Quorvid picks an Urdu voice automatically when your script is written in Urdu. The standard voices include Pakistani Urdu voices (a male and a female option), and the voice adds nothing to the price of a video.</p>

      <h2>Captions that read correctly</h2>
      <p>Urdu and other right-to-left scripts need special handling: letters must join, and words must flow from right to left. Quorvid builds the captions with this in mind, so you can burn them into the video or download subtitle files. We test this with Urdu text during development, and you can always preview before publishing.</p>

      <h2>How to make an Urdu video</h2>
      <ol>
        <li>Open Create and choose <strong>I have a script</strong>.</li>
        <li>Paste your script in Urdu script, one paragraph per scene.</li>
        <li>Set the voice to <strong>Standard voice</strong> and pick your shape, captions and music.</li>
        <li>Generate and download the video.</li>
      </ol>
      <p>You can also describe a topic and ask for an Urdu script. Read it through before you publish, since AI-written Urdu can contain mistakes.</p>

      <h2>Roman Urdu</h2>
      <p>Urdu typed in English letters ("Roman Urdu") is read by an English voice, so it will not sound right. For natural narration, write the script in Urdu script.</p>

      <h2>Translate an existing video into Urdu</h2>
      <p>Already have a video in English? <a href="/ai-video-dubbing/">Video dubbing</a> translates the narration, re-voices it in Urdu and retimes the visuals to match.</p>

      <h2>More languages</h2>
      <p>The same approach works for Hindi, Arabic, Persian, Bengali, Tamil and many more. The standard voices cover 75 languages in total.</p>
""",
        faq=[
            ("Does Quorvid support Urdu captions?", "Yes. Urdu captions are rendered right to left with joined letters, and you can also export .srt and .vtt subtitle files."),
            ("Which voice should I use for Urdu?", "Choose the Standard voice option. It detects Urdu script and uses an Urdu voice automatically."),
            ("Can it write the Urdu script for me?", "You can ask for one, but AI-written Urdu can contain errors, so review it. Many creators paste their own script for full control."),
            ("Does it work for Hindi and Arabic too?", "Yes. Standard voices exist for Hindi, Arabic, Persian, Bengali, Tamil and many other languages."),
        ],
        related=["ai-video-dubbing", "ai-voiceover-generator", "text-to-video"],
    ),
    # ------------------------------------------------------------------------------------------------ dubbing
    dict(
        slug="ai-video-dubbing",
        title="AI Video Translator and Dubbing in 75+ Languages | Quorvid",
        description="Translate a video into another language, re-voice it and keep the visuals in step. Pick a video from your library or upload one. Free voices available.",
        h1="AI video translator: dub a video into another language",
        eyebrow="Translate and dub",
        lead="Reach viewers who don't speak your language. Quorvid translates the narration, speaks it in the new language and retimes the visuals so the video still flows.",
        body="""
      <h2>How dubbing works</h2>
      <ol>
        <li><strong>Choose a source.</strong> Pick a video you made in Quorvid, or upload any video (MP4, MOV, MKV, WEBM or AVI, up to 1 GB).</li>
        <li><strong>Pick a language.</strong> Select the target language, or enter a language code for less common ones.</li>
        <li><strong>Quorvid does the rest.</strong> It translates the narration line by line, generates the new voice, retimes each scene to the new speech and rebuilds the captions.</li>
      </ol>
      <p>For videos made in Quorvid, the original scene text and footage are reused, so there is no transcription step and the result is more accurate. For uploaded videos, the speech is transcribed first.</p>

      <h2>Languages and voices</h2>
      <p>The standard voices cover 75 languages, including right-to-left scripts such as Urdu and Arabic. Premium voices are available for supported languages at a higher price.</p>

      <h2>Pricing by length</h2>
      <p>Dubbing is priced per minute of video, so a short clip costs little. A standard voice is 4 credits per minute and a premium voice is 12 credits per minute. The exact total is shown before you start.</p>

      <h2>What changes and what stays</h2>
      <p>The pictures stay. The spoken narration is replaced by the new language, each scene is stretched or trimmed to fit the new speech, and the captions are rebuilt in the target language. You can add background music if the original had it.</p>

      <h2>Who uses video dubbing</h2>
      <ul>
        <li>Creators who want the same video to reach a second language audience without filming again.</li>
        <li>Teachers and course makers who share lessons with students in other countries.</li>
        <li>Small businesses localising product explainers and how-to videos.</li>
      </ul>

      <h2>For best results</h2>
      <ul>
        <li>Use a video with clear speech and little background noise.</li>
        <li>Avoid sources that already have captions burned into the picture, because they will overlap the new ones.</li>
        <li>Skim the translated text where names or technical terms matter.</li>
      </ul>
""",
        faq=[
            ("Can I dub a video I didn't make in Quorvid?", "Yes. Upload it and Quorvid transcribes the speech, translates it and re-voices it."),
            ("How many languages are supported?", "Standard voices cover 75 languages, including Urdu, Arabic, Hindi and many European and Asian languages."),
            ("Are subtitles included?", "Yes. Captions are rebuilt for the new language and can be burned in, with subtitle files available."),
            ("How is it priced?", "By the minute: 4 credits per minute with a standard voice and 12 with a premium voice. The total is shown first."),
        ],
        related=["urdu-video-generator", "ai-voiceover-generator", "long-video-to-shorts"],
    ),
    # ------------------------------------------------------------------------------------------------ long to shorts
    dict(
        slug="long-video-to-shorts",
        title="Turn Long Videos into Shorts Automatically | Quorvid",
        description="Upload a long video and Quorvid transcribes it, finds the strongest moments and cuts vertical Shorts with captions. Choose how many and how long.",
        h1="Turn a long video into Shorts, automatically",
        eyebrow="Shorts from video",
        lead="A podcast, a lecture, a livestream or a long YouTube video already contains your best short clips. Quorvid finds them and cuts them for you.",
        body="""
      <h2>How it works</h2>
      <ol>
        <li><strong>Add the video.</strong> Upload a file (MP4, MOV, MKV, WEBM or AVI, up to 1 GB) or choose a video you made in Quorvid.</li>
        <li><strong>Transcribe.</strong> The speech is turned into text with word-level timing.</li>
        <li><strong>Find the moments.</strong> Quorvid picks passages that are engaging and stand on their own, such as strong openings and complete thoughts, and spreads the picks across the video.</li>
        <li><strong>Cut and reframe.</strong> Each clip is cut out and framed vertically for 9:16, with captions burned in if you want them.</li>
      </ol>

      <h2>You decide the size</h2>
      <ul>
        <li>Choose how many Shorts to create, from 1 to 10.</li>
        <li>Set the shortest and longest clip length.</li>
        <li>Turn captions and background music on or off.</li>
        <li>Optionally trim long silent gaps.</li>
      </ul>

      <h2>An example</h2>
      <p>Take a 40-minute podcast episode. Upload it, ask for five Shorts between 30 and 45 seconds, leave captions on and turn on silence trimming. When it finishes, you have five vertical clips to review. Keep the strong ones, and publish them over the next week to bring people back to the full episode.</p>

      <h2>Where it helps most</h2>
      <p>Interviews, podcasts, tutorials, talks, game commentary and any video where people speak. Clips need clear speech to be found well, so very noisy recordings give weaker results.</p>

      <h2>Price</h2>
      <p>Each short costs 5 credits. The shorts use free tools on our side, so your 10 free daily credits can pay for them, and the price is shown before you generate.</p>

      <h2>Review before posting</h2>
      <p>Automatic selection is a starting point, not a guarantee that every clip is the best one. Watch the results and keep the ones you like.</p>
""",
        faq=[
            ("What file types can I upload?", "MP4, MOV, MKV, WEBM and AVI, up to 1 GB."),
            ("Are captions added to the clips?", "Yes, if you leave captions on. They are burned in and timed word by word."),
            ("How many Shorts can I get from one video?", "You choose between 1 and 10 per run."),
            ("Can I use a video I made with Quorvid?", "Yes. Pick it from your library instead of uploading a file."),
        ],
        related=["youtube-shorts-generator", "ai-video-dubbing", "guides/how-to-add-captions-to-videos"],
    ),
    # ------------------------------------------------------------------------------------------------ voiceover
    dict(
        slug="ai-voiceover-generator",
        title="AI Voiceover Generator: Free and Premium Voices | Quorvid",
        description="Turn a script into natural narration as an MP3. Choose free standard voices in 75 languages or premium voices, and priced by the minute.",
        h1="AI voiceover generator for scripts, videos and podcasts",
        eyebrow="Script to audio",
        lead="Paste a script, choose a voice and download the narration as an audio file. Use it on its own or as the voice track for any video.",
        body="""
      <h2>Choose your voice</h2>
      <ul>
        <li><strong>Standard voices (free to use):</strong> more than 300 voices across 75 languages and many regional accents.</li>
        <li><strong>Premium voices:</strong> higher-quality voices with a choice of narration styles (balanced, expressive or steady) and a Fast or Best quality setting.</li>
        <li><strong>Voice library:</strong> additional voices you can browse and pick.</li>
      </ul>

      <h2>Who uses it</h2>
      <p>Video creators who don't want to record their own voice, teachers recording lessons, podcasters drafting intros, and anyone who wants to hear how a script sounds before filming. For a complete video with visuals and captions, use <a href="/text-to-video/">text to video</a> instead.</p>

      <h2>Simple, per-minute pricing</h2>
      <p>Narration is charged by length. A standard voice costs 1 credit per minute, and your 10 free daily credits can cover it. A premium voice costs 12 credits per minute at Best quality or 6 at Fast. The total for your script is shown before you generate.</p>

      <h2>Long scripts are fine</h2>
      <p>Scripts up to 20,000 characters can be turned into audio in one go. Narration runs as a background job, so you can leave the page and your audio appears when it is ready.</p>

      <h2>More audio tools</h2>
      <ul>
        <li><strong>Sound effects</strong> from a text description, such as "glass shattering" or "footsteps on gravel".</li>
        <li><strong>Noise removal</strong> to isolate a voice from background sound.</li>
      </ul>

      <h2>Need the video as well?</h2>
      <p>The same voices power <a href="/text-to-video/">text to video</a>, where the narration is combined with visuals and captions automatically.</p>
""",
        faq=[
            ("What format is the audio?", "MP3."),
            ("Are the standard voices really free?", "Standard voices cost 1 credit per minute, and every account gets 10 free credits a day that can pay for them."),
            ("Can I use it commercially?", "Check our Terms and the rules of any platform where you publish."),
            ("Which languages are covered?", "Standard voices cover 75 languages, including Urdu, Hindi, Arabic, Persian, Bengali, Tamil, Spanish, French and German."),
        ],
        related=["text-to-video", "urdu-video-generator", "ai-video-dubbing"],
    ),
    # ------------------------------------------------------------------------------------------------ thumbnails
    dict(
        slug="ai-thumbnail-maker",
        title="AI Thumbnail Maker for YouTube Videos | Quorvid",
        description="Make a YouTube thumbnail from your video's best frame or an AI-generated background, with a bold headline. Also upscale images and remove backgrounds.",
        h1="AI thumbnail maker for YouTube, Shorts and covers",
        eyebrow="Thumbnails and images",
        lead="A thumbnail decides whether a video gets clicked. Pick a finished video, and Quorvid builds a thumbnail from its best frame or from an AI-generated background, with a headline on top.",
        body="""
      <h2>Two ways to build a thumbnail</h2>
      <ul>
        <li><strong>From your video's frame (free):</strong> Quorvid picks a sharp, colourful frame from your video and adds the headline. No credits are used.</li>
        <li><strong>From an AI background:</strong> a new image is generated to match your video, then the headline is added. This costs 4 credits.</li>
      </ul>

      <h2>Sizes that fit the platform</h2>
      <p>The thumbnail follows the shape of your video: a 16:9 video gives a 1280 × 720 thumbnail (YouTube's recommended size), a 9:16 video gives 720 × 1280 and a 1:1 video gives 1080 × 1080.</p>

      <h2>Related image tools</h2>
      <ul>
        <li><strong>AI image generator:</strong> create images from a text description in many aspect ratios.</li>
        <li><strong>Upscale:</strong> enlarge a picture up to four times for 2 credits.</li>
        <li><strong>Remove background:</strong> cut out a subject as a transparent PNG for 4 credits.</li>
      </ul>

      <h2>A simple workflow</h2>
      <ol>
        <li>Finish your video in Quorvid so it appears in your library.</li>
        <li>Open the thumbnail maker for that video and try the free frame option first.</li>
        <li>If the frame isn't striking enough, switch to an AI background.</li>
        <li>Type your own headline, or leave it blank and one is written from the video.</li>
        <li>Download the image and upload it with your video.</li>
      </ol>

      <h2>Tips for better thumbnails</h2>
      <ul>
        <li>Keep the headline short, ideally a few words.</li>
        <li>Use high contrast so it still reads at small size.</li>
        <li>Make sure the image honestly reflects the video.</li>
      </ul>
""",
        faq=[
            ("Is the thumbnail free?", "Using a frame from your video is free. An AI-generated background costs 4 credits."),
            ("Can I change the headline?", "Yes. Type your own headline, or leave it blank and one is written from your video."),
            ("What can I do with the image tools?", "Generate images, upscale them four times and remove backgrounds."),
            ("Do I need a finished video first?", "The thumbnail maker works from a video in your library. The image generator works on its own."),
        ],
        related=["text-to-video", "youtube-shorts-generator", "faceless-video-generator"],
    ),
    # ------------------------------------------------------------------------------------------------ bulk
    dict(
        slug="bulk-video-generator",
        title="Bulk AI Video Generator: Up to 50 Videos at Once | Quorvid",
        description="Paste a list of topics or scripts and make up to 50 videos in one batch, then download them all as a ZIP. Shared style, captions and voice.",
        h1="Bulk video generator: up to 50 videos in one batch",
        eyebrow="Mass produce",
        lead="Planning a month of content? Paste a list of topics, set the style once and let Quorvid make the whole batch while you do something else.",
        body="""
      <h2>How a batch works</h2>
      <ol>
        <li><strong>Add your list.</strong> Put one topic per line, or paste several scripts separated by a line of three dashes.</li>
        <li><strong>Set it once.</strong> Choose video type, shape, length, voice, captions, music and template. They apply to every video in the batch.</li>
        <li><strong>Start.</strong> The videos are processed through the queue, with progress shown for each.</li>
        <li><strong>Download.</strong> Get every finished video as a single ZIP, each in its own folder with subtitle files included.</li>
      </ol>

      <h2>Fair when things go wrong</h2>
      <p>If a video fails, its credits are returned automatically. If your balance can't cover the whole batch, nothing is half-started: the batch is stopped and anything already charged is given back.</p>

      <h2>Choose the voice to control the cost</h2>
      <p>A batch with a standard voice costs 2 credits per video, and your free daily credits can cover some of them. A premium voice adds credits per minute. The total price for the batch is shown before you start.</p>

      <h2>Example: a month of short videos</h2>
      <p>Write 30 topic lines, choose 9:16, a standard voice and bold captions, and start the batch. Thirty standard-voice videos cost 60 credits in total, which is less than a Starter pack (100 credits for $4.99), and some of that is covered by your free daily credits. Download the ZIP, review each video and schedule them across the month.</p>

      <h2>Tips</h2>
      <ul>
        <li>Run a single video first to check the style, then queue the full batch.</li>
        <li>Keep topics specific so each script is distinct.</li>
        <li>Review the results before publishing. Original, checked content performs better and follows platform rules more safely than raw bulk output.</li>
      </ul>
""",
        faq=[
            ("How many videos can I queue?", "Up to 50 per batch."),
            ("Can each video have different settings?", "A batch shares one set of settings. Run another batch for a different style."),
            ("What happens if one video fails?", "Its credits are returned automatically, and the rest of the batch continues."),
            ("How do I get the files?", "Download the whole batch as one ZIP, with a folder per video."),
        ],
        related=["faceless-video-generator", "youtube-shorts-generator", "text-to-video"],
    ),
]


PAGES.append(
    dict(
        slug="connect-claude",
        title="Use Quorvid with Claude: Make Videos by Chatting | Quorvid",
        description="Connect Claude or another AI assistant to your Quorvid account and make videos, shorts and audio just by asking. You set a daily spending limit.",
        h1="Use Quorvid with Claude: make videos by asking",
        eyebrow="Connect to Claude",
        lead="Instead of filling in a form, tell your AI assistant what you want. It makes the video in Quorvid with your credits and brings you the finished file.",
        body="""
      <h2>What it is</h2>
      <p>Claude Desktop, Claude Code and other apps that support the open <em>Model Context Protocol</em> (MCP) can use outside tools. Quorvid provides a small connector for it. Once it is added, you talk to your assistant as usual and it uses Quorvid behind the scenes.</p>

      <h2>An example</h2>
      <p><em>You:</em> Make a vertical 45-second video about why the Moon is slowly drifting away from Earth. Standard voice.</p>
      <p><em>Assistant:</em> That will cost 0 credits today, because your free daily credits cover it. Starting it now... Done. Here is your video, plus a thumbnail.</p>
      <p>The wording is only an illustration. The assistant checks the price first and only uses the tools you allow it to.</p>

      <h2>What the assistant can do</h2>
      <ul>
        <li>Check your credit balance, the price list and the price of a video before it is made.</li>
        <li>Create a video from a topic or your own script, with the voice, shape and style you ask for.</li>
        <li>Check on a video while it renders and give you the download link.</li>
        <li>Turn narration text into audio, and generate images.</li>
        <li>Cut a finished video into Shorts, dub it into another language, and make a thumbnail.</li>
        <li>List your recent videos and the standard voices for a language.</li>
      </ul>

      <h2>Set up in three steps</h2>
      <ol>
        <li><strong>Create a key.</strong> In the Quorvid app, open <em>Connect to Claude</em>, name a key and set its daily spending limit. Copy it. It is shown once.</li>
        <li><strong>Add the connector.</strong> Download <a href="/downloads/quorvid_mcp.py">quorvid_mcp.py</a>, run <code>pip install mcp httpx</code>, and add it to Claude Desktop or Claude Code. The app shows the exact settings with your key filled in.</li>
        <li><strong>Ask for a video.</strong></li>
      </ol>
      <p>You need Python installed. You can check your setup any time with <code>python quorvid_mcp.py --check</code>.</p>

      <h2>You stay in control</h2>
      <ul>
        <li><strong>Daily spending limit.</strong> Each key has its own limit, 50 credits by default. When it is used up, the assistant is told no.</li>
        <li><strong>Price first.</strong> The assistant is told to quote the price before spending, and it can refuse anything above a ceiling you give it.</li>
        <li><strong>Narrow permissions.</strong> A key cannot buy credits, delete your videos or create more keys.</li>
        <li><strong>Revoke any time.</strong> One click switches a key off immediately. Only a scrambled version of each key is stored on our side.</li>
      </ul>

      <h2>What it costs</h2>
      <p>The same credits as the app, with the same free daily credits. A short standard-voice video is 2 credits (often covered by your daily credits), and a one-minute premium-voice video is 14. See <a href="/#pricing">pricing</a>.</p>

      <p><small>Claude is a product of Anthropic. Quorvid is independent and is not affiliated with or endorsed by Anthropic.</small></p>
""",
        faq=[
            ("Which assistants does it work with?", "Claude Desktop and Claude Code, and any other app that supports local MCP connectors."),
            ("Can the assistant spend all my credits?", "No. Each key has a daily limit that you set, and the assistant can't change it."),
            ("Does it cost extra?", "No. It uses the same credits and free daily credits as the app."),
            ("What if a key leaks?", "Revoke it in the app and it stops working immediately. Then create a new one."),
        ],
        related=["text-to-video", "youtube-shorts-generator", "bulk-video-generator"],
    )
)

PAGES.append(
    dict(
        slug="how-it-works",
        title="How Quorvid Works: 1-Minute Video Demo | Quorvid",
        description="Watch how to make a narrated, captioned video in minutes with Quorvid. Demo in English and Hindi, with subtitles in 8 languages.",
        h1="How Quorvid works: a finished video in minutes",
        eyebrow="Demo",
        lead="Watch the one-minute demo. Pick the voice (English or Hindi) and turn on subtitles in your language.",
        body="""
      <div class="demo-card">
        <video id="demo-video" controls preload="metadata" playsinline poster="/assets/video/poster.jpg"></video>
        <div class="demo-controls">
          <div class="demo-voice" role="group" aria-label="Voice language">
            <span>Voice:</span>
            <button type="button" data-voice="en" aria-pressed="true">English</button>
            <button type="button" data-voice="hi" aria-pressed="false">हिन्दी</button>
          </div>
          <label class="demo-subs">Subtitles:
            <select id="demo-subs">
              <option value="off">Off</option>
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
              <option value="ur">اردو</option>
              <option value="ar">العربية</option>
              <option value="es">Español</option>
              <option value="fr">Français</option>
              <option value="pt">Português</option>
              <option value="id">Bahasa Indonesia</option>
            </select>
          </label>
        </div>
      </div>
      <script defer src="/js/demo.js"></script>
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"VideoObject","name":"How Quorvid works","description":"A one-minute demo of making a narrated, captioned video with Quorvid.","thumbnailUrl":"https://quorvid.com/assets/video/poster.jpg","uploadDate":"2026-11-11","contentUrl":"https://quorvid.com/assets/video/quorvid-explainer-en.mp4","duration":"PT50S"}</script>

      <h2>The three steps</h2>
      <ol>
        <li><strong>Type a topic, or paste your own script.</strong> You can write a title, a question or a story idea.</li>
        <li><strong>Choose a voice and a language.</strong> Free standard voices are included, and premium voices cost credits.</li>
        <li><strong>Press Generate.</strong> Quorvid writes the script, records the voice, adds footage and captions, and gives you a finished video in minutes. Vertical, square or wide.</li>
      </ol>

      <h2>What else you can do</h2>
      <ul>
        <li>Dub a video into another language.</li>
        <li>Cut a long video into short clips.</li>
        <li>Make images and voiceovers.</li>
      </ul>

      <h2>Start free</h2>
      <p>Every account gets 10 free credits a day for the free tools, and no card is needed to start. Paid credits are only for premium voices and AI visuals.</p>
""",
        faq=[
            ("Is the demo a real video made with Quorvid?", "The screens are the real app, and the example video in the demo was generated by Quorvid from the topic \"How coffee changed the world\"."),
            ("Do I need a card to start?", "No. You sign in with Google and get free daily credits for the free tools."),
        ],
        related=["text-to-video", "youtube-shorts-generator", "ai-video-dubbing"],
    )
)


GUIDE_PAGES = [
    dict(
        slug="guides/how-to-start-a-faceless-youtube-channel",
        title="How to Start a Faceless YouTube Channel (Step by Step) | Quorvid",
        description="A practical guide to starting a faceless YouTube channel: pick a niche, plan formats, write scripts, add a voice and visuals, and publish consistently.",
        h1="How to start a faceless YouTube channel",
        eyebrow="Guide",
        lead="You don't need a camera or a studio to build a channel. You need a clear topic, a repeatable format and the patience to publish steadily. Here is a simple plan.",
        body="""
      <h2>1. Pick a topic you can sustain</h2>
      <p>Choose a subject you can make dozens of videos about without running out of ideas, and one you know well enough to spot mistakes. History, science facts, personal finance basics, language learning, productivity and storytelling all work as faceless formats. A narrow audience ("study tips for medical students") is easier to serve than a broad one ("education").</p>

      <h2>2. Study what already works</h2>
      <p>Watch the top channels in your niche. Note how long their videos are, how they open, what their thumbnails look like and what viewers ask for in the comments. You are looking for gaps, not for something to copy.</p>

      <h2>3. Choose a repeatable format</h2>
      <p>Pick one or two formats and stick to them: a list ("7 mistakes..."), an explainer ("why does...?"), a short story or a daily fact. A repeatable format makes scripting faster and gives viewers a reason to subscribe.</p>

      <h2>4. Write a script that earns attention</h2>
      <p>Open with a question or a surprising line, keep sentences short and spoken, and end with a clear payoff. Our guide to <a href="/guides/how-to-write-a-youtube-shorts-script/">writing a short script</a> covers the structure. Check every fact before it goes in.</p>

      <h2>5. Add a voice and visuals</h2>
      <p>A faceless video needs a voice that is pleasant to listen to and visuals that match what is being said. Stock footage, simple graphics, AI-generated images or your own pictures all work. Keep the look consistent from one video to the next.</p>

      <h2>6. Add captions</h2>
      <p>Many people watch with the sound off, and captions help everyone follow along. See <a href="/guides/how-to-add-captions-to-videos/">how to add captions</a>.</p>

      <h2>7. Package it: title and thumbnail</h2>
      <p>The title and thumbnail do the job of getting the click. Keep titles clear and specific, and make thumbnails readable at small size with a short headline. Never promise something the video doesn't deliver.</p>

      <h2>8. Publish on a schedule you can keep</h2>
      <p>Consistency beats bursts. Decide how many videos you can realistically make each week and keep to it. Batch-producing videos in one sitting helps a lot.</p>

      <h2>9. Follow the rules and add value</h2>
      <p>Platforms expect original, useful content, and reused or purely mass-produced videos can be limited or demonetised. Add your own research, opinion or structure, and read the platform's current monetisation policies before you rely on income.</p>

      <h2>Where Quorvid fits</h2>
      <p>Quorvid handles steps 4 to 7 for you: it drafts the script (or uses yours), creates the voice, finds visuals, adds captions and builds a thumbnail. You can produce <a href="/bulk-video-generator/">a batch of videos at once</a> and keep a <a href="/faceless-video-generator/">consistent style</a> with brand kits.</p>
""",
        faq=[
            ("Can I make money with a faceless channel?", "It is possible, but there are no guarantees. Income depends on your niche, audience and the platform's rules."),
            ("Do I need to record my own voice?", "No. You can use a synthetic voice, or record yourself if you prefer."),
            ("How many videos should I publish?", "As many as you can keep up consistently, whether that is two a week or one a day."),
        ],
        related=["faceless-video-generator", "bulk-video-generator", "guides/how-to-write-a-youtube-shorts-script"],
        article=True,
    ),
    dict(
        slug="guides/how-to-write-a-youtube-shorts-script",
        title="How to Write a YouTube Shorts Script | Quorvid",
        description="A simple structure for short-form scripts: a hook, one idea, short spoken sentences, a payoff and a loop. With a worked example you can copy.",
        h1="How to write a YouTube Shorts script that holds attention",
        eyebrow="Guide",
        lead="Short videos leave no room for filler. A good script is a hook, one idea and a payoff, written the way people actually speak.",
        body="""
      <h2>The structure</h2>
      <ol>
        <li><strong>Hook (first 1–2 seconds).</strong> A surprising fact, a question or a bold claim.</li>
        <li><strong>Context (a sentence or two).</strong> Just enough to make the hook make sense.</li>
        <li><strong>The idea.</strong> One point, explained simply. If you have two points, make two videos.</li>
        <li><strong>Payoff.</strong> The answer, the twist or the takeaway.</li>
        <li><strong>Loop or call to action.</strong> End so the video can flow back into its start, or ask for one small action.</li>
      </ol>

      <h2>Write for the ear</h2>
      <ul>
        <li>Use short sentences and everyday words. Read your script out loud, and rewrite anything you stumble over.</li>
        <li>Cut every sentence that doesn't move the video forward.</li>
        <li>Avoid reading out numbers, URLs or long lists. They are hard to follow when heard.</li>
      </ul>

      <h2>How long should it be?</h2>
      <p>People speak at roughly 2 to 3 words per second, so a 30-second video is about 60 to 90 words and a 60-second video about 120 to 180. Always check the current maximum length for the platform you are posting on.</p>

      <h2>Plan a visual for each line</h2>
      <p>Change the picture every few seconds. As you write, jot down what should be on screen for each line. In Quorvid you can add a <code>[visual: ...]</code> line before a paragraph to steer the footage for that scene.</p>

      <h2>Worked example (about 40 seconds)</h2>
      <p><em>Hook:</em> Cleopatra lived closer in time to the Moon landing than to the building of the Great Pyramid.</p>
      <p><em>Context:</em> It sounds impossible, but the maths is simple. The Great Pyramid was built around 2,500 years before Cleopatra was born.</p>
      <p><em>Idea:</em> Cleopatra died in 30 BC. The Moon landing happened in 1969. That is about 2,000 years later, which is less than the 2,500 years that separate her from the pyramid.</p>
      <p><em>Payoff:</em> Ancient Egypt lasted so long that the pyramids were already ancient history to Cleopatra.</p>
      <p><em>Loop:</em> So what other history facts have you been picturing in the wrong order?</p>

      <h2>Turn the script into a video</h2>
      <p>Paste it into Quorvid with the <strong>I have a script</strong> option, choose 9:16, pick a voice and caption style, and generate. Or let Quorvid draft a script from a one-line topic and edit it. See the <a href="/youtube-shorts-generator/">Shorts generator</a>.</p>
""",
        faq=[
            ("How do I come up with Shorts ideas?", "Start from questions your audience already asks, surprising facts in your niche and common mistakes beginners make."),
            ("Should I write the script first or pick visuals first?", "Write the script first, then choose visuals line by line."),
            ("Can AI write the script?", "Yes, and Quorvid can draft one from a topic. Edit it and fact-check it before you publish."),
        ],
        related=["youtube-shorts-generator", "text-to-video", "guides/how-to-add-captions-to-videos"],
        article=True,
    ),
    dict(
        slug="guides/how-to-add-captions-to-videos",
        title="How to Add Captions to Videos: Burned-in vs SRT | Quorvid",
        description="Why captions help, the difference between burned-in captions and subtitle files (.srt, .vtt), and how to get accurate word-by-word captions.",
        h1="How to add captions to a video",
        eyebrow="Guide",
        lead="Captions make a video easier to follow in a noisy room, with the sound off, or in a second language. Here is how the main options work and how to pick one.",
        body="""
      <h2>Why captions matter</h2>
      <ul>
        <li>Many people watch with the sound off, especially on a phone in public.</li>
        <li>They help viewers who are deaf or hard of hearing.</li>
        <li>They make it easier to follow fast speech or an unfamiliar accent.</li>
        <li>Text on screen can keep attention on a short video.</li>
      </ul>

      <h2>Burned-in captions vs subtitle files</h2>
      <p><strong>Burned-in (open) captions</strong> are part of the picture. They always show, look the same on every platform and can be styled, but viewers can't turn them off. These are the usual choice for Shorts, Reels and TikTok.</p>
      <p><strong>Subtitle files</strong> (.srt or .vtt) are separate text files with timings. Viewers can switch them on and off, and platforms such as YouTube let you upload them in several languages. These suit longer videos.</p>
      <p>Quorvid gives you both: captions burned into the video, plus .srt and .vtt files for upload.</p>

      <h2>Make captions easy to read</h2>
      <ul>
        <li>Use a large, clear font with strong contrast against the picture.</li>
        <li>Keep each line short, about one short phrase at a time.</li>
        <li>Keep captions inside the safe area so app buttons don't cover them.</li>
        <li>Highlight each word as it's spoken if you want a lively, karaoke-style look.</li>
      </ul>

      <h2>Get the timing right</h2>
      <p>Captions only work if they match the voice. Quorvid takes the timing from the voice itself, so every word is timed to the narration. For uploaded videos, it transcribes the speech with word-level timing first.</p>

      <h2>Check before you publish</h2>
      <p>Automatic transcription can miss names, brand words and unusual terms. Watch the video once with captions on and fix anything that is wrong.</p>

      <h2>Right-to-left languages</h2>
      <p>Languages such as Urdu and Arabic need letters joined and text flowing from right to left. Quorvid builds those captions correctly. Read more on the <a href="/urdu-video-generator/">Urdu video generator</a> page.</p>

      <h2>Three styles in Quorvid</h2>
      <p><strong>Bold</strong> (large, highlights each word), <strong>Minimal</strong> (smaller, thin outline) and <strong>Classic</strong> (plain subtitle bar). Switch between them with one setting when you create a video.</p>
""",
        faq=[
            ("What is the difference between .srt and .vtt?", "Both are plain subtitle formats with timings. SRT is the most widely supported, and VTT is common on the web."),
            ("Should I burn captions in?", "For Shorts, Reels and TikTok, yes. For longer YouTube videos, uploading a subtitle file is often better."),
            ("Can I add captions to a video I already have?", "Quorvid adds captions to videos it makes, including clips cut with Shorts from video and dubbed videos. Uploaded videos are transcribed when you use those tools."),
        ],
        related=["youtube-shorts-generator", "long-video-to-shorts", "urdu-video-generator"],
        article=True,
    ),
]

GUIDES_HUB = dict(
    slug="guides",
    title="Video Creation Guides for Creators | Quorvid",
    description="Practical guides on faceless channels, short-form scripts and captions, written for creators who make videos with AI tools.",
    h1="Guides for making better videos",
    lead="Short, practical guides for creators. No filler, and no promises of overnight success.",
)
