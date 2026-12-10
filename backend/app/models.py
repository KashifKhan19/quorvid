"""Pydantic request/response models and shared enums."""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, field_validator

# Ids that end up inside file paths / file-search patterns (uploaded pictures and videos). Letters and digits only,
# so a request can never smuggle in '*', '..' or '/' to reach somebody else's files.
SafeId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9]{6,64}$")]


class AspectRatio(str, Enum):
    WIDESCREEN = "16:9"   # YouTube, standard
    VERTICAL = "9:16"     # Shorts / Reels / TikTok
    SQUARE = "1:1"        # Instagram feed


class ImageAspectRatio(str, Enum):
    """Every ratio the image generator offers (Stability's full list). Videos stay on the three
    AspectRatio values above -- the render pipeline is built around those."""
    SQUARE = "1:1"
    WIDESCREEN = "16:9"
    VERTICAL = "9:16"
    PORTRAIT_4_5 = "4:5"      # Instagram feed portrait
    LANDSCAPE_5_4 = "5:4"
    LANDSCAPE_3_2 = "3:2"     # classic photo
    PORTRAIT_2_3 = "2:3"      # Pinterest / poster
    ULTRAWIDE = "21:9"        # cinematic banner
    ULTRATALL = "9:21"


def image_dimensions(ratio: str, long_side: int = 1280) -> tuple[int, int]:
    """(width, height) for a "W:H" ratio with the longer side = long_side, both even."""
    w, h = (int(x) for x in ratio.split(":"))
    if w >= h:
        width, height = long_side, round(long_side * h / w)
    else:
        width, height = round(long_side * w / h), long_side
    return width - width % 2, height - height % 2


ASPECT_RATIO_DIMENSIONS = {
    AspectRatio.WIDESCREEN: (1920, 1080),
    AspectRatio.VERTICAL: (1080, 1920),
    AspectRatio.SQUARE: (1080, 1080),
}


class VideoType(str, Enum):
    HISTORY = "history"
    STORY = "story"
    EXPLAINER = "explainer"
    MOTIVATIONAL = "motivational"
    LISTICLE = "listicle"
    NEWS = "news"
    CARTOON = "cartoon"
    MOVIE_EXPLAINER = "movie_explainer"  # plot recap / analysis / ending explained -- ORIGINAL narration + mood visuals, never real film footage
    GAME_LORE = "game_lore"              # lore/story explainer for a game -- same constraint: original narration + mood visuals only
    CUSTOM = "custom"


class VisualSource(str, Enum):
    STOCK = "stock"       # Pexels/Pixabay only
    AI = "ai"              # AI-generated images only (requires a key)
    AI_VIDEO = "ai_video"   # AI-generated VIDEO clips (requires a key, real per-second cost -- never
                            # selected automatically by AUTO, must be explicitly chosen)
    AUTO = "auto"           # AI if configured, else stock, else generated gradients


class ScriptMode(str, Enum):
    PROMPT = "prompt"   # AI writes the script from a topic/prompt
    SCRIPT = "script"   # user supplies the full script verbatim


class ImageStyle(str, Enum):
    PHOTOREALISTIC = "photorealistic"
    CINEMATIC = "cinematic"
    CARTOON = "cartoon"
    ANIME = "anime"
    FANTASY_ART = "fantasy_art"
    DIGITAL_PAINTING = "digital_painting"
    WATERCOLOR = "watercolor"
    THREE_D_RENDER = "three_d_render"
    SKETCH = "sketch"
    MINIMALIST = "minimalist"


class JobStatus(str, Enum):
    QUEUED = "queued"
    WRITING_SCRIPT = "writing_script"
    GENERATING_VOICE = "generating_voice"
    SOURCING_VISUALS = "sourcing_visuals"
    ANALYZING = "analyzing"  # repurpose jobs: transcribing + scoring the source video
    TRANSLATING = "translating"  # translation jobs: translating narration to the target language
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"


class ReferenceImage(BaseModel):
    asset_id: SafeId
    description: str = Field("", description="What this image shows -- helps the script writer match it to the right scene.")


class ImageUploadResponse(BaseModel):
    asset_id: str
    filename: str
    url: str


class CreateVideoRequest(BaseModel):
    mode: ScriptMode = ScriptMode.PROMPT
    prompt: Optional[str] = Field(None, description="Topic/idea for AI script writing (mode=prompt)")
    script: Optional[str] = Field(None, description="Full narration script, one scene per paragraph (mode=script)")
    tts_script: Optional[str] = Field(
        None,
        description="Optional spoken version of `script` (mode=script), one paragraph per scene, read by the "
                    "voice instead of `script` while captions/subtitles still show `script`. Used to give a "
                    "voice the script it pronounces best, e.g. Urdu vocabulary written in Devanagari for a "
                    "Hindi voice, with captions kept in Urdu. Paragraph count must match the script's scenes.",
    )
    video_type: VideoType = VideoType.EXPLAINER
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL
    target_duration_seconds: int = Field(60, ge=10, le=1800)
    voice: str = "auto"
    visual_source: VisualSource = VisualSource.AUTO
    captions: bool = True
    music: bool = True
    music_style: str = Field(
        "auto",
        description="Which generated background-music style to use when music=true and no real "
                    "files are in storage/assets/music/ -- 'auto' picks a style matching video_type "
                    "(see /api/music/styles for the full list), or pin an exact style name.",
    )
    title: Optional[str] = None
    caption_style: str = Field(
        "bold",
        description="Visual theme for burned-in captions: 'bold' (big karaoke-highlight, the "
                    "default), 'minimal' (smaller, thin outline, subtle highlight), or 'classic' "
                    "(plain white subtitle bar, no per-word highlight). See /api/caption-styles.",
    )
    template: str = Field(
        "classic",
        description="Editing template controlling the transition between scenes and Ken Burns "
                    "pan/zoom intensity (the CapCut-style feature) -- 'classic' reproduces the "
                    "app's original fade-to-black behavior exactly; every other template opts "
                    "into real cross-dissolve/wipe/slide transitions between scenes. See "
                    "/api/templates.",
    )
    extra_aspect_ratios: list[AspectRatio] = Field(
        default_factory=list,
        description="Also render this same video (same script/voice/music, re-cropped) at these "
                    "additional aspect ratios in one job -- e.g. make the 9:16 primary and also get "
                    "a 16:9 and 1:1 variant for other platforms, without re-running script/TTS. "
                    "Duplicates of aspect_ratio are ignored. Results land in the job's `variants` field.",
    )
    brand_kit_id: Optional[str] = Field(
        None,
        description="Apply a saved Brand Kit (see /api/brand-kits) -- its logo is watermarked onto "
                    "the video and its default voice/music style/caption style fill in for any of "
                    "this request's fields left at 'auto'/'bold'.",
    )
    generate_seo: bool = Field(
        True,
        description="Also generate a title/description/hashtags pack for the finished video (uses "
                    "the configured LLM key if present, else a simple template -- no extra key "
                    "needed either way). Result lands in the job's `seo` field.",
    )
    export_subtitles: bool = Field(
        True,
        description="Also write standalone .srt/.vtt subtitle files alongside the burned-in "
                    "captions, for platforms that want native caption uploads.",
    )
    reference_images: list[ReferenceImage] = Field(
        default_factory=list,
        description="User-uploaded images (via /api/assets/upload-image) the script writer can "
                    "smart-match to scenes whose content actually fits, instead of stock/AI visuals.",
    )
    images_only: bool = Field(
        False,
        description="Build the video entirely around reference_images -- no stock/AI visuals ever. "
                    "In prompt mode, scene count is forced to match image count and the LLM writes "
                    "narration built around each image (in whatever order tells the best story) "
                    "instead of writing a script first and hoping images happen to fit afterward. "
                    "Requires at least one reference image.",
    )
    narration_style: Literal["balanced", "expressive", "steady"] = Field(
        "balanced",
        description="ElevenLabs delivery preset: 'balanced' (default), 'expressive' (livelier storytelling, "
                    "good for Shorts) or 'steady' (even, documentary). Ignored for the free built-in voices.",
    )
    narration_quality: Literal["best", "fast"] = Field(
        "best",
        description="ElevenLabs model: 'best' = Multilingual v2 (highest quality), 'fast' = Flash v2.5 "
                    "(about half the characters billed, slightly less expressive). Ignored for free voices.",
    )
    visual_filter: str = Field(
        "none",
        description="Content preset for stock footage: 'none' (default), 'islamic' (skips results "
                    "described with other religions' symbols, holidays, horror, alcohol, parties, "
                    "revealing clothing, etc.) or 'family' (horror/alcohol/revealing only). Matching "
                    "is on the stock provider's own description of each clip, so it catches most "
                    "but not every unsuitable clip -- still review the output.",
    )
    blocked_visual_terms: list[str] = Field(
        default_factory=list,
        description="Extra words to skip in stock-footage results, on top of visual_filter.",
    )

    @field_validator("images_only")
    @classmethod
    def images_only_requires_images(cls, v, info):
        if v and not info.data.get("reference_images"):
            raise ValueError("images_only requires at least one reference image")
        return v

    @field_validator("prompt", "script")
    @classmethod
    def strip_text(cls, v):
        return v.strip() if isinstance(v, str) else v


class BatchItem(BaseModel):
    prompt: Optional[str] = None
    script: Optional[str] = None
    title: Optional[str] = None


class CreateBatchRequest(BaseModel):
    items: list[BatchItem] = Field(..., min_length=1, max_length=50)
    mode: ScriptMode = ScriptMode.PROMPT
    video_type: VideoType = VideoType.EXPLAINER
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL
    target_duration_seconds: int = Field(45, ge=10, le=1800)
    voice: str = "auto"
    visual_source: VisualSource = VisualSource.AUTO
    captions: bool = True
    music: bool = True
    music_style: str = "auto"
    caption_style: str = "bold"
    template: str = "classic"
    brand_kit_id: Optional[str] = None
    generate_seo: bool = True
    export_subtitles: bool = True
    narration_style: Literal["balanced", "expressive", "steady"] = "balanced"
    narration_quality: Literal["best", "fast"] = "best"
    visual_filter: str = "none"
    blocked_visual_terms: list[str] = Field(default_factory=list)


class JobResponse(BaseModel):
    id: str
    status: JobStatus
    progress: int = 0
    message: str = ""
    created_at: str
    updated_at: str
    request: dict
    script: Optional[str] = None
    segments: Optional[list[dict]] = None
    output_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[float] = None
    error: Optional[str] = None
    batch_id: Optional[str] = None
    category: Optional[str] = None
    provider: Optional[str] = None  # standalone image jobs only: "ai" / "stock" / "placeholder" -- which tier actually served it
    variants: Optional[dict] = None  # extra_aspect_ratios output -- {"16:9": "/media/.../output_16x9.mp4", ...}
    seo: Optional[dict] = None  # {"titles": [...], "description": "...", "hashtags": [...]}
    subtitle_srt_url: Optional[str] = None
    subtitle_vtt_url: Optional[str] = None


class BrandKit(BaseModel):
    id: str
    name: str
    logo_url: Optional[str] = None
    default_voice: str = "auto"
    default_music_style: str = "auto"
    default_caption_style: str = "bold"
    outro_text: Optional[str] = Field(None, description="Shown as a closing title card, e.g. a channel handle or CTA.")
    created_at: str
    updated_at: str


class CreateBrandKitRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    default_voice: str = "auto"
    default_music_style: str = "auto"
    default_caption_style: str = "bold"
    outro_text: Optional[str] = Field(None, max_length=200)

    @field_validator("name", "outro_text")
    @classmethod
    def strip_str(cls, v):
        return v.strip() if isinstance(v, str) else v


class UpdateBrandKitRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    default_voice: Optional[str] = None
    default_music_style: Optional[str] = None
    default_caption_style: Optional[str] = None
    outro_text: Optional[str] = Field(None, max_length=200)


class Recipe(BaseModel):
    """A saved combination of Create-page settings (video_type, aspect_ratio, voice,
    visual_source, music_style, caption_style, ...) for one-click reuse -- what makes a
    returning user's second video faster than their first."""
    id: str
    name: str
    settings: dict
    created_at: str
    updated_at: str


class SaveRecipeRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    settings: dict = Field(..., description="Whichever Create-page fields the frontend wants to remember (video_type, aspect_ratio, voice, visual_source, music, music_style, captions, caption_style, extra_aspect_ratios, brand_kit_id).")

    @field_validator("name")
    @classmethod
    def strip_name(cls, v):
        return v.strip()


class VoiceInfo(BaseModel):
    short_name: str
    display_name: str
    gender: str
    locale: str
    style_tags: list[str] = []


class RepurposeRequest(BaseModel):
    """Long-video-to-shorts: analyze a video and cut N engaging shorts from it."""
    source_job_id: Optional[str] = Field(None, description="Reuse a video this app rendered")
    source_upload_id: Optional[SafeId] = Field(None, description="A video uploaded via /api/repurpose/upload")
    num_shorts: int = Field(3, ge=1, le=10)
    min_duration: int = Field(15, ge=5, le=120)
    max_duration: int = Field(60, ge=10, le=180)
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL
    captions: bool = True
    music: bool = False
    music_style: str = Field(
        "auto",
        description="Which generated background-music style to use when music=true (see "
                    "/api/music/styles) -- 'auto' picks a calm default since shorts cut from "
                    "arbitrary source footage have no video_type to match against.",
    )


class UploadResponse(BaseModel):
    upload_id: str
    filename: str
    duration_seconds: float
    original_duration_seconds: Optional[float] = Field(None, description="Set only when trim_silence removed dead air -- the length before trimming, so the UI can show how much was cut.")


class TranslateRequest(BaseModel):
    """Dubs a video into another language: translates the narration, re-voices it, retimes
    the visuals to the new speech length, and rebuilds captions. Requires an LLM key (for
    translation) -- edge-tts's free voices cover 100+ locales, so no additional key is
    needed for the voice itself.

    Two source kinds:
      - source_job_id: a video this app rendered -- reuses its exact per-scene narration
        text and clip files (no re-transcription needed, so it's faster and more accurate).
      - source_upload_id: any video uploaded via /api/repurpose/upload -- transcribed with
        faster-whisper first (same engine the Shorts-repurposing feature uses), then each
        transcribed segment is treated the same way a scene is for the source_job_id path.
    """
    source_job_id: Optional[str] = Field(None, description="Reuse a video this app rendered")
    source_upload_id: Optional[SafeId] = Field(None, description="Any video uploaded via /api/repurpose/upload")
    aspect_ratio: Optional[AspectRatio] = Field(
        None, description="Required for source_upload_id (arbitrary videos have no aspect ratio on record); ignored for source_job_id, which reuses its own.",
    )
    target_language_code: str = Field(..., description="BCP-47-ish language code, e.g. 'es', 'fr', 'hi', 'ur'")
    target_language_name: str = Field(..., description="Human-readable name for prompts/UI, e.g. 'Spanish'")
    voice: str = "auto"
    captions: bool = True
    music: bool = False
    music_style: str = Field(
        "auto",
        description="Which generated background-music style to use when music=true (see "
                    "/api/music/styles) -- 'auto' matches the source video's video_type when "
                    "translating one of this app's own videos, else falls back to a calm default.",
    )


class AudioRequest(BaseModel):
    """Script -> narration audio, no video. Free by default: edge-tts's neural voices (no
    API key, no cost) -- ElevenLabs is used automatically instead if ELEVENLABS_API_KEY is
    configured, for even higher quality, but nothing here requires a paid key to work."""
    script: str = Field(..., min_length=1, max_length=20000)
    voice: str = "auto"

    @field_validator("script")
    @classmethod
    def strip_script(cls, v):
        return v.strip()


class ImageGenRequest(BaseModel):
    """Standalone prompt -> image, no video involved. Same zero-key-friendly philosophy as
    the rest of the app: with a Stability key configured it's real AI generation in the
    chosen style; without one it still produces something (stock photo search, then a
    guaranteed placeholder card) rather than failing outright -- the response's `provider`
    field always says honestly which tier actually served it."""
    prompt: str = Field(..., min_length=1, max_length=2000)
    style: ImageStyle = ImageStyle.PHOTOREALISTIC
    aspect_ratio: ImageAspectRatio = ImageAspectRatio.SQUARE

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, v):
        return v.strip()


class ImageBatchItem(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)


class CreateImageBatchRequest(BaseModel):
    """Mass-produce images: a list of prompts, one style + aspect ratio applied to all --
    mirrors CreateBatchRequest for videos."""
    items: list[ImageBatchItem] = Field(..., min_length=1, max_length=50)
    style: ImageStyle = ImageStyle.PHOTOREALISTIC
    aspect_ratio: ImageAspectRatio = ImageAspectRatio.SQUARE


class AvatarRequest(BaseModel):
    """Talking-head avatar video via D-ID: a script + a face (either a public image URL you
    already have, or one of the stock presenter photos the app fetches from Pexels) -- D-ID
    turns it into a lip-synced talking video. Requires D_ID_API_KEY (paid, small free/trial
    credit balance) -- unlike the rest of the app's optional integrations, there's no
    zero-key fallback here, since there's no free way to generate a real lip-synced video."""
    script: str = Field(..., min_length=1, max_length=1500)
    source_image_url: str = Field(..., description="Public URL of a face photo -- either pasted by the user or picked from /api/avatar/presets.")
    voice_id: str = Field("en-US-JennyNeural", description="Azure neural voice id (D-ID proxies Microsoft TTS internally -- no separate Azure key needed).")

    @field_validator("script")
    @classmethod
    def strip_script(cls, v):
        return v.strip()

    @field_validator("source_image_url")
    @classmethod
    def strip_url(cls, v):
        v = v.strip()
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("source_image_url must be a public http(s) URL -- D-ID's servers fetch it directly and can't reach a local file")
        return v


class SoundEffectRequest(BaseModel):
    """Text -> a short sound effect clip (not speech) -- e.g. "glass shattering",
    "footsteps on gravel". No free fallback, same as voice cloning."""
    text: str = Field(..., min_length=1, max_length=500)
    duration_seconds: Optional[float] = Field(None, ge=0.5, le=22.0)


class LipSyncRequest(BaseModel):
    """Free, no-API talking-head avatar -- the offline alternative to the Avatar Video
    feature above. A script + a face photo YOU uploaded (never a URL -- this never
    fetches or reuses anyone else's photo, it only animates what you provide) turns into
    a lip-synced talking video, entirely on this machine. Needs a one-time setup (see
    README) -- reports itself honestly unconfigured otherwise, same as every other
    optional integration in this app."""
    script: str = Field(..., min_length=1, max_length=1500)
    source_image_asset_id: SafeId = Field(..., description="From /api/assets/upload-image -- your own uploaded photo.")
    voice: str = "auto"

    @field_validator("script")
    @classmethod
    def strip_script(cls, v):
        return v.strip()


class SlideshowItem(BaseModel):
    asset_id: SafeId = Field(..., description="From /api/assets/upload-image -- same upload endpoint Create's reference images use.")
    caption: Optional[str] = Field(None, max_length=200, description="Optional on-screen text shown only during this slide.")


class SlideshowRequest(BaseModel):
    """The CapCut-style feature: your own photos (no AI script, no narration -- pure
    editing) dropped into a template's transitions/timing/music. Order of `items` is the
    slide order."""
    items: list[SlideshowItem] = Field(..., min_length=1, max_length=50)
    title: Optional[str] = None
    template: str = Field("smooth", description="See /api/templates -- also controls per-slide duration here (no narration to derive one from).")
    aspect_ratio: AspectRatio = AspectRatio.VERTICAL
    music: bool = True
    music_style: str = "auto"
    captions: bool = True  # whether per-slide `caption` text (if given) is actually burned in
    caption_style: str = "bold"
    brand_kit_id: Optional[str] = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, v):
        return v.strip() if isinstance(v, str) else v


class UserResponse(BaseModel):
    id: str
    email: str
    name: str
    picture: Optional[str] = None
    is_admin: bool = False
    daily_quota: Optional[int] = None
    credit_balance: int = 0
    referral_code: Optional[str] = None
    referred_by: Optional[str] = None
    # Free daily credits (a separate pool that refills every day -- not part of credit_balance)
    free_daily_left: int = 0
    free_daily_per_day: int = 0


class AuthConfigResponse(BaseModel):
    auth_configured: bool
    turnstile_configured: bool
    turnstile_site_key: Optional[str] = None
    support_email: Optional[str] = None


class TurnstileVerifyRequest(BaseModel):
    token: str


class UpdateUserRequest(BaseModel):
    is_admin: Optional[bool] = None
    disabled: Optional[bool] = None
    daily_quota: Optional[int] = Field(None, description="Overrides DEFAULT_DAILY_QUOTA for this one account -- 0 or negative means unlimited.")


# --- Billing / credits / referrals ------------------------------------------------

class CreditPackageResponse(BaseModel):
    id: str
    name: str
    credits: int
    price_cents: int
    active: bool = True


class CreateCheckoutRequest(BaseModel):
    package_id: str


class CheckoutSessionResponse(BaseModel):
    """Stripe: a hosted page to redirect to (`checkout_url`). Paddle: the pieces the browser needs to open
    Paddle's payment box (`transaction_id`, `client_token`, `environment`)."""
    provider: str = "stripe"
    checkout_url: Optional[str] = None
    transaction_id: Optional[str] = None
    client_token: Optional[str] = None
    environment: Optional[str] = None
    email: Optional[str] = None


class ReferralInfoResponse(BaseModel):
    referral_code: str
    referral_link: str
    referred_signups: int
    referred_purchases: int
    credits_earned: int
    reward_percent: int  # % of a referee's first purchase (in credits) the referrer earns
    discount_percent: int  # % off a referee's own first purchase


class AdminAdjustCreditsRequest(BaseModel):
    delta: int = Field(..., description="Positive to add credits, negative to remove them.")
    note: Optional[str] = Field(None, max_length=200)


class AdminCreditCostUpdate(BaseModel):
    cost: int = Field(..., ge=0)


class AdminCreditPackageUpdate(BaseModel):
    name: Optional[str] = None
    credits: Optional[int] = Field(None, gt=0)
    price_cents: Optional[int] = Field(None, gt=0)
    active: Optional[bool] = None


class AdminCreateCreditPackageRequest(BaseModel):
    name: str
    credits: int = Field(..., gt=0)
    price_cents: int = Field(..., gt=0)


class AdminSiteConfigUpdate(BaseModel):
    signup_bonus_credits: Optional[int] = Field(None, ge=0)
    free_daily_credits: Optional[int] = Field(None, ge=0, le=1000)
    free_basic_max_seconds: Optional[int] = Field(None, ge=10, le=600)
    referral_reward_percent: Optional[int] = Field(None, ge=0, le=100)
    referral_discount_percent: Optional[int] = Field(None, ge=0, le=100)
