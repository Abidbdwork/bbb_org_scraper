import json
import logging
import os
import re
from datetime import datetime
import pandas as pd
from parsel import Selector
from unidecode import unidecode
from seleniumbase import Driver
import requests
import time

logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')


class BBB_org_scraper:
    def __init__(self):
        self.headless = True
        root = os.path.dirname(__file__)
        self.output = os.path.join(root, 'output')
        os.makedirs(self.output, exist_ok=True)
        env = dict(os.environ)
        if env.get('JENKINS_URL'):
            urls = env.get("Input_urls")
            if urls:
                urls = [i.strip() for i in urls.splitlines() if i.strip()]
                logging.info(f"Total Input urls found: {len(urls)}")
            else:
                raise Exception("No Input urls found")
        else:
            # temp use
            # urls = ["https://www.bbb.org/search?find_country=USA&find_latlng=40.76%2C-73.99&find_loc=10001&find_text=cleaning&page=4"]
            urls = [input("Please enter the BBB URL you would like to scrape: ")]

        self.urls = urls
        self.cookies_records = None
        self.user_agent = None
        self.main_records = []
        self.start_process()

    def start_process(self):
        for url in self.urls:
            self.get_cookies(url)
            logging.info(f"Cookie: {self.cookies_records}")
            self.record_collector(url)

        main_df = pd.DataFrame(self.main_records)
        main_df.to_excel(os.path.join(self.output, "output.xlsx"), index=False)

    def get_cookies(self, Url):
        driver = Driver(uc=True, headless=self.headless)
        try:
            driver.get(Url)
            time.sleep(2)
            user_agent = driver.execute_script("return navigator.userAgent;")
            # print("User-Agent:", user_agent)
            self.user_agent = user_agent
            cookie_records = driver.get_cookies()
            if cookie_records:
                self.cookies_records = cookie_records
                logging.info("New cookies collected successfully")

            with open("cookies.json", "w", encoding="utf-8") as f:
                f.write(json.dumps(cookie_records, indent=4))
        finally:
            driver.quit()

    def record_collector(self, Url):
        headers = {
            'accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'accept-language': 'en-US,en;q=0.9,bn;q=0.8,de;q=0.7',
            'priority': 'u=0, i',
            'sec-fetch-dest': 'document',
            'sec-fetch-mode': 'navigate',
            'sec-fetch-site': 'same-origin',
            'sec-fetch-user': '?1',
            'upgrade-insecure-requests': '1',
            # 'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36',
            'user-agent': self.user_agent,
            'cookie': self.cookie_maker(self.cookies_records)
        }
        while True:
            response = requests.get(Url, headers=headers)
            page_dom = Selector(response.text)
            next_page_url = page_dom.xpath('//a[@rel="next"]/@href').get()
            if response.status_code == 200:
                if next_page_url:
                    Url = next_page_url
                    self.main_records += self.listing_parser(page_dom)
                    logging.info(f"Next page url: {Url}")
                else:
                    logging.info("No more page")
                    break
            elif response.status_code in [401, 402, 403, 429]:
                self.get_cookies(Url)

    def listing_parser(self, Page_dom):
        c_date = datetime.now().date()
        search_data = Page_dom.xpath("//script[@type='application/ld+json'][contains(text(),'SearchResultsPage')]/text()").get({})
        search_data = json.loads(search_data)
        company_categories = Page_dom.xpath('//h3/following-sibling::p/text()').getall()
        phone_numbers = Page_dom.xpath('//a[contains(@href, "tel")]/text()').getall()
        # company_name = "".join([i for i in page_dom.xpath('//h3//span[last()]/text()').getall() if i.strip()]).strip()
        # company_address = "".join([i.strip() for i in page_dom.xpath('//a[contains(@href, "tel")]/following-sibling::p/text()').getall() if i.strip()]).strip()
        phone_to_category = dict(zip(phone_numbers, company_categories))
        phone_key_to_category = {self.key_maker(i): phone_to_category[i] for i in phone_to_category}

        results = search_data.get('mainEntity', {}).get('itemListElement')
        parsed_data = []
        for result in results:
            data = result.get('item', {})
            company_name = data.get('name')
            address = data.get('address', {})
            city = address.get('addressLocality')
            state = address.get('addressRegion')
            zip_code = address.get('postalCode')
            street = address.get('streetAddress')
            country = address.get('addressCountry')
            phone = data.get('telephone')
            data_id = self.key_maker(phone)
            url = data.get('url')
            scrape_date = c_date
            category_name = phone_key_to_category.get(self.key_maker(data_id))
            full_address = f"{street} {city}, {state}, {zip_code}, {country}"
            temp = {"Business name": company_name, "Business phone number": phone, "Complete address": full_address, "Website": url, "Business category": category_name,
                    "City": city, "Street address": street, "Zip code": zip_code, "Source URL": url, "Collection date": scrape_date}
            parsed_data.append(temp)
        return parsed_data

    @staticmethod
    def key_maker(String):
        return "".join(re.findall(r"\w+", unidecode(String).lower()))

    @staticmethod
    def cookie_maker(Cookie_records):
        return "; ".join(["=".join([i['name'], i['value']]) for i in Cookie_records])


if __name__ == '__main__':
    BBB_org_scraper()
