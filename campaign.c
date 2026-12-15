#include "campaign.h"

Logbook logbook = {{0, 0, 0}, {ANCHORAGE, ANCHORAGE, ANCHORAGE}, 0, {0,0,0}};
const char *const aceName[3] = {"Aurora Kite","Glass Saint","Ember Twins"};
int expeditionRank(int race) { return logbook.sorties[race]; }
void logExpedition(int race, int chapter) {
    if ((unsigned)chapter<3 && logbook.sorties[race]==chapter)
        logbook.sorties[race]=(unsigned char)(chapter+1);
}
char *const campaignName[] = {"The Last Mile", "The Broken Diadem", "A Voice for the Deep"};
char *const fleetName[] = {"Tern survey tender", "Votive prism ark", "Canticle seedship"};
char *const captain[] = {"Pilot Sen", "Cantor Eshe", "The First Voice"};
char *const objective[] = {"Break the outer sentry", "Break the inner battery", "Destroy the command core",
                           "Hold your core for 3 waves", "Breach the battery by wave 5",
                           "Claim 2 uplinks or break the core", "Land 3 siege hits within 5 waves",
                           "Break the pulse flagship core"};
char *const reward[] = {"License / second chassis", "License / third chassis", "Act II / support chassis",
                        "Kits / first and second chassis", "Kit / third chassis",
                        "License / assault chassis", "Kits / support and assault", "Black Iris / campaign complete"};
char *const terrainNote[] = {"North berm cuts ranged damage", "Midline coils cycle fire faster", "South shoals slow heavy frames"};

/* Each dispatch is two radio lines; the reply doubles as optional field instruction. */
const Transmission dispatches[3][PORTS] = {
    {{"Last Light", "Eleven homesteads on one weak signal.", "Kites pair shots. Spread the line.", "Eleven windows light up on the mesa."},
     {"Vacuum Lease", "Their toll gate holds our air tanks.", "Lead with Rigs. Armor buys time.", "The tankers land without a tariff."},
     {"The Open Band", "One relay left. Give the sky back.", "Arrays outrange the line. Screen them.", "No one owns the signal anymore."},
     {"Dead Reckoning", "A survey crew is still out there.", "Hold three waves. Keep the core lit.", "The crew brings its field kits home."},
     {"Night Freight", "We have five tides to board a hulk.", "Invest in a breach, not the relay.", "We salvage a new Array assembly."},
     {"Weather Eye", "Two unmapped buoys see a second sun.", "Patchwings keep your relay crew up.", "Both buoys point to the Black Iris."},
     {"Needle Exchange", "Our cargo needs a hole in their net.", "Three siege hits open the corridor.", "The relief convoy slips through."},
     {"Black Iris", "That is no sun. The gate is firing.", "Rams breach walls. Watch pulse fire.", "The last colony answers on clearband."}},
    {{"The First Shard", "A stolen lens sings from the vault.", "Guards lead. Their shields take point.", "One true note returns to the choir."},
     {"Glass Witness", "Our exiles keep the second fragment.", "Harps arc between clustered targets.", "The exiles give their names again."},
     {"Crownless", "The throne is empty. Break its echo.", "Lances spike on every third volley.", "The empire ends. The Court remains."},
     {"Votive Watch", "Stand vigil over the pilgrim ships.", "Keep your core alive for three waves.", "The pilgrims offer two votive lenses."},
     {"The Ninth Bell", "The last archive falls in five bells.", "Break both walls before time runs out.", "The final lens survives the collapse."},
     {"Split Canticle", "Two tones make a forbidden chord.", "Wardens renew the shields near them.", "The choir locates the buried ark."},
     {"Ransom Glass", "They carry our children under glass.", "Send three strikes against the walls.", "The hostages walk out unharmed."},
     {"Ash Coronation", "The blind regent commands the Iris.", "Fangs cut armor. Expect pulse fire.", "No regent can command this sky."}},
    {{"A Thin Note", "The fen has lost its smallest voices.", "Twins hatch in pairs. Fill the gaps.", "The hatcheries begin to answer."},
     {"Borrowed Breath", "Something below the ice is breathing.", "Eels heal. Let the brood screen them.", "A buried voice joins the chorus."},
     {"Unison", "The silent machine eats our song.", "Pods burst once. Aim for a crowd.", "For the first time, the deep sings."},
     {"Nursery Tide", "Guard the eggs until the third tide.", "Your core must survive three waves.", "Two new strains wake in the nursery."},
     {"Molting Moon", "A seed is trapped inside that shell.", "Five waves to shatter the battery.", "The old seed teaches a new shape."},
     {"Twin Spores", "Two small voices drift beyond reach.", "Moths nurse the brood at the relay.", "The deep remembers a starless door."},
     {"Shell Crossing", "The young cannot cross this shell.", "Breach it three times in five waves.", "The spawn thread their way to water."},
     {"Mouth of Night", "The starless door is drinking light.", "Drive Stags beyond the pulse band.", "The dark opens. New voices take wing."}}
};

int theaterFor(int race, int port) {
    static const unsigned char offset[PORTS] = {0, 1, 2, 2, 0, 1, 2, 0};
    return (race + offset[port]) % 3;
}
int defenderFor(int race, int port) {
    static const unsigned char offset[PORTS] = {1, 2, 1, 2, 2, 2, 1, 2};
    return (race + offset[port]) % 3;
}
int portOpen(int race, int port) {
    static const unsigned char need[PORTS] = {0, 1, 2, 1, 2, 4, 32, 32};
    return (logbook.cleared[race] & need[port]) == need[port];
}
int branchPort(int port) {
    static const unsigned char sibling[PORTS] = {3, 4, 4, 0, 1, 6, 5, 6};
    return sibling[port];
}
int sideContract(int port) { return port == 3 || port == 4 || port == 6; }
int rosterKinds(int race) {
    int mask = logbook.cleared[race];
    return 1 + !!(mask & 1) + !!(mask & 2) + !!(mask & 4) + !!(mask & 32);
}
int rosterKits(int race) {
    int mask = logbook.cleared[race];
    return ((mask & 8) ? 3 : 0) | ((mask & 16) ? 4 : 0) | ((mask & 64) ? 24 : 0);
}
int guidance(int race) { return !(logbook.quiet & (1 << race)); }
void logVictory(int race, int port) {
    if (port == BLACK_IRIS && !(logbook.cleared[race] & (1 << port)))
        logbook.quiet |= 1 << race;
    logbook.cleared[race] |= 1 << port;
    logbook.lastPort[race] = (unsigned char)port;
}
