"""Which mode to use for which rod, and honestly what isn't played. Shown in the rod finder.

(rod, mode id, played: full | reel, note). "reel" means the fish is reeled in but the rod's extra is left alone.
Rods that aren't listed only change numbers or act by themselves, so Normal covers them completely.
"""
OWN = "experimental"
RODS = [
    ("Pinion's Aria", "pinions_aria", "full", ""),
    ("Oppressor", "oppressor", "full", ""),
    ("Halibut Harpoon", "halibut_harpoon", "full", "Use it as a rod, not as the harpoon gun."),
    ("Lullaby", "lullaby", "full", ""),
    ("Tranquility Rod", "tranquility", "full", ""),
    ("Candy Cane-Clobber", "candy_cane", "full", ""),
    ("Starshell Rod", "starshell", "full", ""),
    ("Santa's Miracle", "santas_miracle", "full", ""),
    ("Fruitline", "fruitline", "full", ""),
    ("Igneous Rupturer", "igneous_rupturer", "full", ""),
    ("Meteoric Rod", "meteoric", "full", ""),
    ("xorcist", "xorcist", "full", ""),
    ("Dutchman's Rod", "dutchmans_rod", "full", ""),
    ("Requiem", "requiem", "full", ""),
    ("Santa's Wishkeeper", "santas_wishkeeper", "full", ""),
    ("Lemonade Serenade", "lemonade_serenade", "full", ""),
    ("Cupid's Bow", "cupids_bow", "full", "Set Hold time so it lets go above 80%."),
    ("Maelstrom", "maelstrom", "full", "Set Hold time so it lets go above 80%."),
    ("Stellarwave Melody", "normal", "reel", "The zodiac signs aren't clicked."),
    ("Noiseform", "normal", "reel", "The shapes aren't played."),
    ("Jinglestar Rod", "normal", "reel", "The bell isn't rung on purpose."),
    ("Record Breaker", "normal", "reel", "The record isn't played."),
    ("MiguRod", "normal", "reel", "Slashes aren't dodged or countered."),
    ("D.R.E.D.", "normal", "reel", "Its own part of the reel isn't played."),
    ("Black Fairy", "normal", "reel", "Soul Judgement isn't aimed at."),
    ("Ancient Idol Rod", "normal", "reel", "It stays on the fish during Idol's Curse, which costs progress."),
    ("Bellona's Waraxe", "normal", "reel", "Its second minigame isn't played."),
    ("Remembrance", "normal", "reel", "It changes the reel in a way that isn't supported yet."),
    ("Dreambreaker", "normal", "reel", "It changes the reel in a way that isn't supported yet."),
    ("Silly Fun Happy Rod", "normal", "reel", "It changes the reel in a way that isn't supported yet."),
    ("Floatie Rod", "normal", "reel", "It changes the reel in a way that isn't supported yet."),
    ("Castbound", "normal", "reel", "Its own part of the reel isn't played."),
    ("Splitbranch Twig", "normal", "reel", "Its own part of the reel isn't played."),
    ("Verdant Oath", "normal", "reel", "Recoloured bar: fine. Its own part of the reel isn't played."),
    ("Blade Of Glorp", "normal", "reel", "The laser isn't avoided or aimed at."),
    ("Apollo's Sunshot", "normal", "full", "The meter fills by itself while reeling."),
    ("Darkheart", "normal", "full", "The dark bar is recognised by itself."),
    ("Luminescent Oath", "normal", "full", "The recoloured bar is recognised by itself."),
    ("Tryhard Rod", "normal", "full", "The bar is tiny, so expect to lose more fish."),
    ("Masterline Rod", "normal", "full", "If it copies a rod with its own minigame, use that rod's mode."),
    ("Krampus Kutter", "normal", "full", "The slashes happen by themselves."),
    ("Northstar Line Rod", "normal", "full", "The stars fall by themselves."),
    ("Milk Rod", "normal", "full", ""),
    ("Astraeus Serenade", "normal", "full", "The stars fall by themselves."),
    ("Rod of the Singularity", "normal", "full", ""),
    ("Poseidon's Lance", "normal", "full", "Works best with the fish in the middle, which is where Normal keeps it."),
]


def rod_list():
    return [{"name": n, "mode": m, "played": p, "note": t} for n, m, p, t in sorted(RODS, key=lambda r: r[0].lower())]
