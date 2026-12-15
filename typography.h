#ifndef TYPOGRAPHY_H
#define TYPOGRAPHY_H

/* Coordinates are native screen pixels; y is the top of the face's line box.
   Text pointers and their contents must remain valid and unchanged until reset.
   At most 64 distinct field origins may be submitted between uiTypeReset calls.
   Rectangles may straddle the 320x224 viewport but not exceed its dimensions. */
enum UiFace { UI_BODY, UI_TITLE, UI_LABEL, UI_VALUE, UI_HINT, UI_ALERT, UI_TEAM, UI_HOT, UI_DARK };
enum UiAlign { UI_LEFT, UI_RIGHT };
void uiText(int x,int y,int width,int face,int align,const char *text);
/* Centers visible ink in the native rectangle; text must remain persistent. */
void uiCaption(int x,int y,int width,int height,int face,const char *text);
void uiNumber(int x,int y,int width,int value,int face);
void uiTypeReset(void);

#endif
