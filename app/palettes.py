from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    paper: str
    panel: str
    text: str
    muted: str
    band: str
    band_text: str
    edge: str
    detail: str
    focus: str
    error: str
    soft: str
    hover: str
    pressed: str
    soft_text: str
    hover_text: str
    secondary: str
    secondary_hover: str
    secondary_text: str
    secondary_hover_text: str
    swatches: tuple


DEFAULT_PALETTE = "Heritage Club"
PALETTES = {
    DEFAULT_PALETTE: Palette(
        paper="#FCF4E7", panel="#FDF9F0", text="#4E3425", muted="#725B48",
        band="#513A2D", band_text="#FDF9F0", edge="#C19B6E", detail="#E4D2AE",
        focus="#652122", error="#652122", soft="#B8C6AE", hover="#263D2B",
        pressed="#1C3022", soft_text="#263D2B", hover_text="#FDF9F0",
        secondary="#FDF9F0", secondary_hover="#E4D2AE",
        secondary_text="#652122", secondary_hover_text="#652122",
        swatches=("#FCF4E7", "#C19B6E", "#513A2D", "#652122", "#B8C6AE"),
    ),
    "Cyberpop": Palette(
        paper="#1B1A35", panel="#272549", text="#F3E9FD", muted="#CABDDF",
        band="#3A4E93", band_text="#FFFFFF", edge="#5994CE", detail="#DBE8FF",
        focus="#DF9BF1", error="#FFAEDF", soft="#C9A7EF", hover="#5C58BB",
        pressed="#3D388E", soft_text="#1B1A35", hover_text="#FFFFFF",
        secondary="#DBCCF6", secondary_hover="#5C58BB",
        secondary_text="#211943", secondary_hover_text="#FFFFFF",
        swatches=("#5C58BB", "#B957CE", "#5994CE", "#3A4E93"),
    ),
    "Aqua": Palette(
        paper="#E9F8FA", panel="#F4FBFC", text="#03256C", muted="#325469",
        band="#03256C", band_text="#FFFFFF", edge="#0892A5", detail="#B9EEF0",
        focus="#2541B2", error="#8A2441", soft="#89DDE0", hover="#075D68",
        pressed="#04434C", soft_text="#03256C", hover_text="#FFFFFF",
        secondary="#D7F3F4", secondary_hover="#89DDE0",
        secondary_text="#03256C", secondary_hover_text="#03256C",
        swatches=("#03256C", "#2541B2", "#06908F", "#0CA4A5", "#0892A5"),
    ),
    "Dark Crimson": Palette(
        paper="#1B1A1A", panel="#262525", text="#E6DDBC", muted="#C2B8A0",
        band="#690202", band_text="#E6DDBC", edge="#A6534A", detail="#E6DDBC",
        focus="#D98B81", error="#FDA99D", soft="#E6DDBC", hover="#822626",
        pressed="#690202", soft_text="#262525", hover_text="#E6DDBC",
        secondary="#E6DDBC", secondary_hover="#822626",
        secondary_text="#262525", secondary_hover_text="#E6DDBC",
        swatches=("#262525", "#E6DDBC", "#822626", "#690202"),
    ),
    "Dune": Palette(
        paper="#FFF3D6", panel="#FFF9EA", text="#593325", muted="#76503B",
        band="#593325", band_text="#FFF9EA", edge="#D98841", detail="#F2D479",
        focus="#934828", error="#8A3327", soft="#F2D479", hover="#98532C",
        pressed="#753C21", soft_text="#593325", hover_text="#FFF9EA",
        secondary="#FBE8AF", secondary_hover="#ECB769",
        secondary_text="#593325", secondary_hover_text="#593325",
        swatches=("#F2D479", "#ECB769", "#D98841", "#A65D33", "#593325"),
    ),
    "Turtle Hermit": Palette(
        paper="#F5F3F4", panel="#E7E5E8", text="#01080A", muted="#455063",
        band="#1C4595", band_text="#E7E5E8", edge="#E76A24", detail="#FBBC42",
        focus="#1C4595", error="#8F2B20", soft="#FBBC42", hover="#E76A24",
        pressed="#CC541B", soft_text="#01080A", hover_text="#01080A",
        secondary="#FBBC42", secondary_hover="#E76A24",
        secondary_text="#01080A", secondary_hover_text="#01080A",
        swatches=("#E76A24", "#FBBC42", "#1C4595", "#01080A", "#E7E5E8"),
    ),
}
