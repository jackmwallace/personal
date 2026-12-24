JMW, HOME PAGE
==============

index.html    the screen: logo and links
photos.html   the album directory and the photographs
add.html      paste a Lightroom link here to add an album
albums/       one small text file per album (your five are already in)
splice.py     reads those links, fetches the pictures, writes photos.js
.github/      tells GitHub to run splice.py and publish the result

No frameworks, no build tools. The font is inside each page, so the home
page is one 8 KB file.


PUTTING IT UP (once)
--------------------
1. On GitHub, make a public repository called  homepage  and put all of
   these files in it, on the branch called main. The .github folder is
   hidden on a Mac: press Cmd-Shift-. in Finder to see it.
2. In the repository: Settings, Pages, Source: "GitHub Actions".
3. Actions tab, "Publish", "Run workflow". The site appears at
   https://jackmwallace.github.io/homepage/

If you call the repository something else, change REPO in add.html.

Each Lightroom album must be shared with "Anyone can view". If one cannot
be read, the Actions log says which, and the album still appears on the
photos page as a link to Lightroom.


SUBSTACK
--------
The Substack link points to https://jackwallace.substack.com/ . If your
address is different, search index.html for "substack" and change it.


ADDING AN ALBUM
---------------
Open add.html, paste the link and a title, press SAVE TO DISK, then press
"Commit changes" on GitHub. New pictures in an existing album are picked up
each night.
