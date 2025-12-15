from icalendar import Calendar, Event
import datetime as dt
from bs4 import BeautifulSoup as bs
from bs4 import Tag
import requests
import logging
from datetime import datetime as dt
from datetime import timedelta
from threading import Thread, Lock

logging.basicConfig(level=logging.DEBUG)

MONTH_MAP = {
    "janv.": "01",
    "févr.": "02",
    "mars":  "03",
    "avr.":  "04",
    "mai":   "05",
    "juin":  "06",
    "juil.": "07",
    "août":  "08",
    "sept.": "09",
    "oct.":  "10",
    "nov.":  "11",
    "déc.":  "12",
}

# TCMS_URL    = "https://competitions.ffbb.com/ligues/occ/comites/0031/clubs/occ0031007/equipes/200000005139285"
TCMS_URL  = "https://competitions.ffbb.com/ligues/naq/comites/0040/clubs/naq0040018/equipes/200000005137987"

def GetYear(month: str):
    if int(month) < 7:
        return dt.now().year +1
    else :
        return dt.now().year

class Game:
    
    Gameday = ""
    Date = ""
    Time = ""
    AwayHome = ""
    Opponent = ""
    Link = ""
    Gym = ""
    Address = ""
    MapsLink = ""
    
    def AddInfo(self, value: str):
        if self.Gameday == "":
            self.addGameday(value)
        elif self.Date == "" :
            self.addDate(value)
        elif self.AwayHome == "":
            self.addAwayHome(value)
        elif self.Opponent == "" :
            self.addOpponent(value)
        elif self.Link == "":
            self.addLink(value)
            
    def addGameday(self, value : str):
        self.Gameday = value
        
    def addDate(self, value : str):
        date = value.split()
        
        self.Time = date[2] 
        self.Date = f"{date[0]}/{MONTH_MAP[date[1]]}/{GetYear(MONTH_MAP[date[1]])}"
        
    def addAwayHome(self, value : str):
        self.AwayHome = value
    
    def addOpponent(self, value : str):
        self.Opponent = value
    
    def addLink(self, value : str):
        self.Link = "https://competitions.ffbb.com" + value
        
    def ExtractLocation(self):
        if self.Link == "":
            logging.error(f"Don't have a link to extract from, {self.Opponent} / {self.Date}")
            return 
        try:
            page = requests.get(self.Link, timeout=3)
        except requests.exceptions.Timeout:
            logging.error(f"Could not get response before timeout on {self.Link}")
            return
        if page.status_code != 200:
            logging.error(f"Could not load the link to this game info, {self.Opponent} / {self.Date} : {self.Link}")
            return 
        
        soup = bs(page._content, "html.parser")
        information_div = soup.find("div",{"id":"informations"})
        location_div = information_div.find("div",text="Salle")
        sub_div = location_div.find_next_sibling("div")
        
        text_div = sub_div.find_all("div", recursive=False)
        for div in text_div:
            if "Nom" in div.text:
                self.Gym = div.text.split("Nom")[1]
            elif "Adresse" in div.text:
                self.Address = div.text.split("Adresse")[1]
                maps_logo = div.find("a")
                self.MapsLink = maps_logo.attrs["href"]
        
    # TODO : find a way to either validate or retrieve the gym's address through the maps link 
    # AND/OR the Gym name + displayed address on the page
    # So far tried geopy but it isn't consistent with the data at our disposition
    def RetrieveAddressFromMaps(self):
        return
        
    def __dict__(self) -> dict[str,dict]:
        d = {
            "time": self.Time,
            "name":self.Opponent,
            "awayHome": self.AwayHome,
            "location": self.Gym,
            "direction": self.Address,
            "maps": self.MapsLink
        }
        
        return d        



def RetrieveGameInfo(url: str):
    games = {}
    page = requests.get(url,
                        headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:145.0) Gecko/20100101 Firefox/145.0",
                            "Accept-Language": "fr-FR,fr;q=0.9",
                            })
    
    if page.status_code != 200:
        logging.fatal(f"Could not retrieve the requested page at {url}\nError {page.status_code}")
        exit(0)
    
    soup = bs(page._content, "html.parser")
    calendar_div = soup.find("div",{"id":"calendar"})
    first_block = calendar_div.find("div",{"data-onboarding":"team"})
    second_block = first_block.find_next_sibling("div")

    game_divs_str = ""
    for div in first_block.find_all("div", recursive=False):
        game_divs_str += str(div)
    for div in second_block.find_all("div", recursive=False):
        game_divs_str += str(div)

    game_divs = bs(game_divs_str, "html.parser")

    lock = Lock()
    threads = []
    for game_line in game_divs.find_all("div", recursive=False) :
        t = Thread(target=extractGameFromHTML, args=(games, lock, game_line))
        threads.append(t)
    
    for t in threads: 
        t.start()
    for t in threads: 
        t.join()
    return games

def extractGameFromHTML(games, lock: Lock, game_line: Tag):
    game = Game()
    left_column = game_line.find("div")
    right_column = left_column.find_next_sibling("div")
    game_date = ""
        # Extract game information from the "left" column of the fake table
    for string in left_column.find_all("div"):
        if "#" not in string.text:
            game_date += string.text 
            game.AddInfo(string.text) 
            
        
    # Extract the info from the "right" column : opponent name and link to the game info page
    extracted_link_tags = right_column.find_all("a")
    opponent = extracted_link_tags[0].text
    game.AddInfo(opponent)
        
    link_game_info = extracted_link_tags[1].attrs["href"]
    game.AddInfo(link_game_info)
    game.ExtractLocation()
    
    with lock:
        games[game.Date] = game.__dict__()
    
def CreateCalendar(data : dict[str, dict]):
    cal = Calendar()
    cal.add("prodid", "-//Pierre B/FR")
    cal.add("summary", "My FFBB calendar")
    
    for date in data.keys():
        game_info = data[date]
        new_game = Event()
        game_date = dt.strptime(date + "T"+game_info["time"],"%d/%m/%YT%Hh%M")
        new_game.add("summary",game_info["name"])
        new_game.add("dtstart", game_date)
        new_game.add("dtend", game_date + timedelta(hours=1))
        new_game.add("location", f"{str(game_info['location']).lower().capitalize()}, {game_info['direction']}")
        logging.info(f"[{game_date}] : {game_info["awayHome"]} vs {game_info['name']}   {game_info["location"]}, {game_info['direction']}")
        cal.add_component(new_game)
    
    with open("test_calendar.ics","wb") as f:
        f.write(cal.to_ical())
        f.close()


def main():
    data = RetrieveGameInfo(TCMS_URL)
    CreateCalendar(data)
    return


if __name__ == "__main__":
    main()