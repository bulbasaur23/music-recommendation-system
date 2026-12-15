"""The curated "famous" artists (Task 8b, option A): about 10 per seed genre.

Famous artists get daily new-release checks, a back-catalog top 50 (instead of
10), and their top 10 songs are never evicted. The list is hand-picked rather than
derived from charts, because chart presence swings with the seasons (Sinatra is
"famous" every December). Ids were resolved once with an iTunes artist search and
checked by name; they are fixed here, never looked up at runtime. English-language
catalog (user decision 2026-12-15): only CHART_GENRES, and no artists who mostly sing
in another language; instrumental artists (classical, film scores, jazz) stay. Review it about
once a year. Later (option C, once there are enough users) usage data can rank
artists instead.
"""

from typing import NamedTuple


class FamousArtist(NamedTuple):
    itunes_artist_id: int
    name: str
    genre: str  # one of CHART_GENRES' names


# Resolved 2026-12-15: 178/180 exact name matches; JAY-Z is "JAŸ-Z" on Apple and
# A. R. Rahman has three ids (3249567 is the main one: "Jai Ho!"). Every id was checked
# against its top songs.
FAMOUS_ARTISTS: tuple[FamousArtist, ...] = (
    # Pop
    FamousArtist(159260351, "Taylor Swift", "Pop"),
    FamousArtist(183313439, "Ed Sheeran", "Pop"),
    FamousArtist(262836961, "Adele", "Pop"),
    FamousArtist(32940, "Michael Jackson", "Pop"),
    FamousArtist(20044, "Madonna", "Pop"),
    FamousArtist(412778295, "Ariana Grande", "Pop"),
    FamousArtist(1065981054, "Billie Eilish", "Pop"),
    FamousArtist(1031397873, "Dua Lipa", "Pop"),
    FamousArtist(277293880, "Lady Gaga", "Pop"),
    FamousArtist(278873078, "Bruno Mars", "Pop"),
    # Rock
    FamousArtist(3296287, "Queen", "Rock"),
    FamousArtist(136975, "The Beatles", "Rock"),
    FamousArtist(994656, "Led Zeppelin", "Rock"),
    FamousArtist(1249595, "The Rolling Stones", "Rock"),
    FamousArtist(5040714, "AC/DC", "Rock"),
    FamousArtist(487143, "Pink Floyd", "Rock"),
    FamousArtist(106621, "Guns N' Roses", "Rock"),
    FamousArtist(158038, "Fleetwood Mac", "Rock"),
    FamousArtist(122782, "Bon Jovi", "Rock"),
    FamousArtist(6906197, "Foo Fighters", "Rock"),
    # Hip-Hop/Rap
    FamousArtist(111051, "Eminem", "Hip-Hop/Rap"),
    FamousArtist(271256, "Drake", "Hip-Hop/Rap"),
    FamousArtist(368183298, "Kendrick Lamar", "Hip-Hop/Rap"),
    FamousArtist(2715720, "Kanye West", "Hip-Hop/Rap"),
    FamousArtist(1352449404, "JAY-Z", "Hip-Hop/Rap"),
    FamousArtist(105998, "2Pac", "Hip-Hop/Rap"),
    FamousArtist(5499810, "The Notorious B.I.G.", "Hip-Hop/Rap"),
    FamousArtist(549236696, "Travis Scott", "Hip-Hop/Rap"),
    FamousArtist(278464538, "Nicki Minaj", "Hip-Hop/Rap"),
    FamousArtist(289550, "Outkast", "Hip-Hop/Rap"),
    # R&B/Soul
    FamousArtist(1419227, "Beyoncé", "R&B/Soul"),
    FamousArtist(13952, "Whitney Houston", "R&B/Soul"),
    FamousArtist(46726, "Stevie Wonder", "R&B/Soul"),
    FamousArtist(127329, "Marvin Gaye", "R&B/Soul"),
    FamousArtist(98742, "Aretha Franklin", "R&B/Soul"),
    FamousArtist(15885, "Usher", "R&B/Soul"),
    FamousArtist(316069, "Alicia Keys", "R&B/Soul"),
    FamousArtist(605800394, "SZA", "R&B/Soul"),
    FamousArtist(479756766, "The Weeknd", "R&B/Soul"),
    FamousArtist(442122051, "Frank Ocean", "R&B/Soul"),
    # Electronic
    FamousArtist(5468295, "Daft Punk", "Electronic"),
    FamousArtist(3726283, "The Chemical Brothers", "Electronic"),
    FamousArtist(39883194, "Aphex Twin", "Electronic"),
    FamousArtist(78011850, "deadmau5", "Electronic"),
    FamousArtist(356545647, "Skrillex", "Electronic"),
    FamousArtist(145072812, "Justice", "Electronic"),
    FamousArtist(789023, "Moby", "Electronic"),
    FamousArtist(1455262408, "Fred again..", "Electronic"),
    FamousArtist(553899, "Kraftwerk", "Electronic"),
    FamousArtist(526404, "Massive Attack", "Electronic"),
    # Dance
    FamousArtist(201955086, "Calvin Harris", "Dance"),
    FamousArtist(5557599, "David Guetta", "Dance"),
    FamousArtist(298496035, "Avicii", "Dance"),
    FamousArtist(430932944, "Martin Garrix", "Dance"),
    FamousArtist(4091218, "Tiësto", "Dance"),
    FamousArtist(375569761, "Swedish House Mafia", "Dance"),
    FamousArtist(980795202, "Marshmello", "Dance"),
    FamousArtist(635806094, "Kygo", "Dance"),
    FamousArtist(368433979, "Zedd", "Dance"),
    FamousArtist(520848228, "Disclosure", "Dance"),
    # Country
    FamousArtist(70936, "Johnny Cash", "Country"),
    FamousArtist(535066, "Dolly Parton", "Country"),
    FamousArtist(329451, "Garth Brooks", "Country"),
    FamousArtist(829142092, "Morgan Wallen", "Country"),
    FamousArtist(815635315, "Luke Combs", "Country"),
    FamousArtist(129974, "Shania Twain", "Country"),
    FamousArtist(71676, "Willie Nelson", "Country"),
    FamousArtist(1752134, "Chris Stapleton", "Country"),
    FamousArtist(63399334, "Carrie Underwood", "Country"),
    FamousArtist(205322, "Kenny Chesney", "Country"),
    # Jazz
    FamousArtist(44984, "Miles Davis", "Jazz"),
    FamousArtist(120199, "John Coltrane", "Jazz"),
    FamousArtist(518462, "Louis Armstrong", "Jazz"),
    FamousArtist(73568, "Ella Fitzgerald", "Jazz"),
    FamousArtist(39525, "Duke Ellington", "Jazz"),
    FamousArtist(37299, "Billie Holiday", "Jazz"),
    FamousArtist(45058, "Thelonious Monk", "Jazz"),
    FamousArtist(478880, "Charles Mingus", "Jazz"),
    FamousArtist(51639, "Herbie Hancock", "Jazz"),
    FamousArtist(1001750, "Norah Jones", "Jazz"),
    # Classical
    FamousArtist(7420827, "Ludovico Einaudi", "Classical"),
    FamousArtist(54782697, "Max Richter", "Classical"),
    FamousArtist(275557, "Yo-Yo Ma", "Classical"),
    FamousArtist(5519614, "Lang Lang", "Classical"),
    FamousArtist(20536649, "Hilary Hahn", "Classical"),
    FamousArtist(791154, "Philip Glass", "Classical"),  # instrumental; replaced Andrea Bocelli
    FamousArtist(11862, "Johann Sebastian Bach", "Classical"),
    FamousArtist(12374, "Wolfgang Amadeus Mozart", "Classical"),
    FamousArtist(1130028, "Ludwig van Beethoven", "Classical"),
    FamousArtist(316783, "Frédéric Chopin", "Classical"),
    # Alternative
    FamousArtist(657515, "Radiohead", "Alternative"),
    FamousArtist(112018, "Nirvana", "Alternative"),
    FamousArtist(62820413, "Arctic Monkeys", "Alternative"),
    FamousArtist(148662, "Linkin Park", "Alternative"),
    FamousArtist(889780, "Red Hot Chili Peppers", "Alternative"),
    FamousArtist(6483093, "The Killers", "Alternative"),
    FamousArtist(471744, "Coldplay", "Alternative"),
    FamousArtist(349736311, "twenty one pilots", "Alternative"),
    FamousArtist(358714030, "Imagine Dragons", "Alternative"),
    FamousArtist(290242959, "Tame Impala", "Alternative"),
    # Reggae
    FamousArtist(3174628, "Bob Marley & The Wailers", "Reggae"),
    FamousArtist(461717, "Peter Tosh", "Reggae"),
    FamousArtist(30804, "Jimmy Cliff", "Reggae"),
    FamousArtist(1515131285, "Damian Marley", "Reggae"),
    FamousArtist(155138, "Sean Paul", "Reggae"),
    FamousArtist(68616, "Shaggy", "Reggae"),
    FamousArtist(524856, "UB40", "Reggae"),
    FamousArtist(2379983, "Toots & The Maytals", "Reggae"),
    FamousArtist(1587884, "Burning Spear", "Reggae"),
    FamousArtist(446244433, "Chronixx", "Reggae"),
    # Blues
    FamousArtist(75207, "B.B. King", "Blues"),
    FamousArtist(26643, "Muddy Waters", "Blues"),
    FamousArtist(484957, "Stevie Ray Vaughan", "Blues"),
    FamousArtist(95657, "Howlin' Wolf", "Blues"),
    FamousArtist(97536, "John Lee Hooker", "Blues"),
    FamousArtist(10811, "Etta James", "Blues"),
    FamousArtist(314626, "Robert Johnson", "Blues"),
    FamousArtist(97577, "Buddy Guy", "Blues"),
    FamousArtist(266463936, "Gary Clark Jr.", "Blues"),
    FamousArtist(878402, "Joe Bonamassa", "Blues"),
    # Metal
    FamousArtist(3996865, "Metallica", "Metal"),
    FamousArtist(546381, "Iron Maiden", "Metal"),
    FamousArtist(165907, "Black Sabbath", "Metal"),
    FamousArtist(886834, "Ozzy Osbourne", "Metal"),
    FamousArtist(6907568, "Slipknot", "Metal"),
    FamousArtist(462715, "System Of A Down", "Metal"),
    FamousArtist(488289, "Megadeth", "Metal"),
    FamousArtist(154707, "Judas Priest", "Metal"),
    FamousArtist(155209, "Pantera", "Metal"),
    FamousArtist(6766228, "Avenged Sevenfold", "Metal"),
    # Singer/Songwriter
    FamousArtist(462006, "Bob Dylan", "Singer/Songwriter"),
    FamousArtist(203373, "Joni Mitchell", "Singer/Songwriter"),
    FamousArtist(54657, "Elton John", "Singer/Songwriter"),
    FamousArtist(485953, "Billy Joel", "Singer/Songwriter"),
    FamousArtist(485677, "Leonard Cohen", "Singer/Songwriter"),
    FamousArtist(207815, "James Taylor", "Singer/Songwriter"),
    FamousArtist(34495, "Carole King", "Singer/Songwriter"),
    FamousArtist(178834, "Bruce Springsteen", "Singer/Songwriter"),
    FamousArtist(328583953, "Noah Kahan", "Singer/Songwriter"),
    FamousArtist(697833299, "Phoebe Bridgers", "Singer/Songwriter"),
    # Soundtrack
    FamousArtist(454295032, "Hans Zimmer", "Soundtrack"),
    FamousArtist(63748, "John Williams", "Soundtrack"),
    FamousArtist(281035, "Ennio Morricone", "Soundtrack"),
    FamousArtist(2898817, "Howard Shore", "Soundtrack"),
    FamousArtist(391832320, "Ludwig Göransson", "Soundtrack"),
    FamousArtist(5581431, "Ramin Djawadi", "Soundtrack"),
    FamousArtist(486493, "Danny Elfman", "Soundtrack"),
    FamousArtist(611137, "Alan Silvestri", "Soundtrack"),
    FamousArtist(306767183, "Hildur Guðnadóttir", "Soundtrack"),
    FamousArtist(74486938, "Joe Hisaishi", "Soundtrack"),
)
