from dataclasses import dataclass
from datetime import datetime
import matplotlib.pyplot as plt
import math
import os

try:
    import FreeCAD as App
    import Part
    import FreeCADGui as Gui

    doc = App.newDocument("Testing_build")

except ImportError:
    None

@dataclass
class Point:
    x: float
    y: float

@dataclass
class Box:
    top_left: Point
    bottom_right: Point
    height: float = 0
    z: float = 0
    id: str = None
    @property
    def top_right(self):
        return Point(
            self.bottom_right.x,
            self.top_left.y
        )
    @property
    def bottom_left(self):
        return Point(
            self.top_left.x,
            self.bottom_right.y
        )
    @property
    def center(self):
        return Point(
            (self.top_left.x + self.bottom_right.x) / 2,
            (self.top_left.y + self.bottom_right.y) / 2
        )

@dataclass
class Post(Box):
    ending: str = None  # "block", "paver", or "concrete"


#print(obj.top_left.x)  # 0
#print(deck.top_right.y)    # 96

class Main:
    # a ramp is a ramp without a deck, think about that
    def __init__(self,deck=None,ramp=None,stairs=None):
        self.deck_config=deck
        self.ramp_config=ramp
        self.stairs_config_list=stairs

        if (ramp != None):
            self.deck_ramp=True
            self.ramp_connection_side = ramp["Ramp_connection_side"]
            self.ramp_connection_corner = ramp["Ramp_connection_corner"]  
            self.ramp_connection_offset = ramp["Ramp_connection_offset"]
        else:
            self.ramp_connection_side="GIBER"
            self.deck_ramp=False
        if (stairs != None):
            self.deck_stairs=True
        else:
            self.deck_stairs=False
        print("Deck ramp:", self.deck_ramp)
        print("Deck stairs:", self.deck_stairs)
        # costansts (inches)
        self.frame_lumber_width=1.5
        self.frame_lumber_height=5.5
        self.max_joist_spacing = 24 

        self.decking_lumber_width=5.5
        self.decking_lumber_height=1

        self.post_width=3.5
        self.post_height_above_frame=41.5#36

        # deck block height 7.5 in
        # deck block post set height = 6 in
        self.deckblock_height=7
        self.deckblock_post_offset=1.5

        self.paver_height=1.5

        # Stairs
        self.stair_run=11

        # handrsil
        self.handrail_board_width=1.5
        self.handrail_board_height=3.5
        self.top_handrail_Z=self.post_height_above_frame-self.handrail_board_height
        self.middle_handrail_Z=12.5+(self.frame_lumber_height-self.handrail_board_height) #################### MIDLE HANDRAIL HEIGHT

        # cleats
        self.min_cleat_length=3.5

        self.concrete_depth=12

        self.ramp_width=48

        self.max_span=96


        if self.deck_config != None:
            self.design_deck(self.deck_config,self.ramp_config,self.stairs_config_list)

    def design_mat_list_add(self,box):

        box_length=box.top_left.x-box.bottom_left.x
        box_width=box.top_left.y-box.bottom_left.y

        lookup={
            "2x4": {"Width": 1.5,"Height":3.5,"Lengths":["8ft","10ft","12ft","16ft"]},
            "2x6": {"Width": 1.5,"Height":5.5,"Lengths":["8ft","10ft","12ft","16ft"]},
            "2x8": {"Width": 1.5,"Height":7.5,"Lengths":["8ft","10ft","12ft","16ft"]},
            "2x10": {"Width": 1.5,"Height":9.5,"Lengths":["8ft","10ft","12ft","16ft"]},
            "2x12": {"Width": 1.5,"Height":11.5,"Lengths":["8ft","10ft","12ft","16ft"]},
            "4x4": {"Width": 3.5,"Height":3.5,"Lengths":["8ft","10ft","12ft","16ft"]}
        }

        for lumber_type, dimensions in lookup.items():
            if box_length >= dimensions["Lengths"][0] and box_width >= dimensions["Width"]:
                self.design_mat_list.append({
                    "Type": lumber_type,
                    "Width": dimensions["Width"],
                    "Height": dimensions["Height"],
                    "Length": dimensions["Lengths"][0]
                })



    def design_deck(self,config,ramp_config_input=None,stairs_config_input=None):
        self.deck_length = int(config["Length"])
        self.deck_width = int(config["Width"])
        self.deck_height_to_door = int(config["height_to_door"])
        self.pavers_house = config["pavers_house"]
        self.no_handrail_side = config["No_handrail_side"]
        self.deck_decking_orientation = config["decking_orientation"]

        #
        # Frame
        #
        # Left and right sides full length
        if (self.deck_length>self.deck_width or self.deck_width == self.deck_length):
            left_frame=Box(Point(0, 0),Point(self.frame_lumber_width, -self.deck_length),self.frame_lumber_height,0,"Frame")
            right_frame=Box(Point(self.deck_width-self.frame_lumber_width, 0),Point(self.deck_width, -self.deck_length),self.frame_lumber_height,0,"Frame")
            # 3 inch short
            back_frame=Box(Point(self.frame_lumber_width, 0),Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width),self.frame_lumber_height,0,"Frame") 
            front_frame=Box(Point(self.frame_lumber_width, -self.deck_length+self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.deck_length),self.frame_lumber_height,0,"Frame")
        else:
            back_frame=Box(Point(0, 0),Point(self.deck_width, -self.frame_lumber_width),self.frame_lumber_height,0,"Frame")
            front_frame=Box(Point(0, -self.deck_length+self.frame_lumber_width),Point(self.deck_width, -self.deck_length),self.frame_lumber_height,0,"Frame")
            # 3 inch short
            left_frame=Box(Point(0, -self.frame_lumber_width),Point(self.frame_lumber_width, -self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Frame")
            right_frame=Box(Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width),Point(self.deck_width, -self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Frame")

        frame=[left_frame,right_frame,back_frame,front_frame]

        #frame=[] #########################################################################################################################
        
        #
        # joists
        #
        joists = []
        if self.deck_decking_orientation == "Width":
            interior_width = self.deck_width - (2 * self.frame_lumber_width)
            num_spaces = math.ceil(interior_width / self.max_joist_spacing)
            spacing = interior_width / num_spaces
            for i in range(1, num_spaces):
                x = self.frame_lumber_width + (i * spacing)
                joists.append(Box(Point(x - self.frame_lumber_width/2, -self.frame_lumber_width),Point(x + self.frame_lumber_width/2,-self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Joist"))
        else:
            interior_length = self.deck_length - (2 * self.frame_lumber_width)
            num_spaces = math.ceil(
                interior_length / self.max_joist_spacing
            )
            spacing = interior_length / num_spaces
            for i in range(1, num_spaces):
                y = -(self.frame_lumber_width +(i * spacing))
                joists.append(Box(Point(self.frame_lumber_width, y - self.frame_lumber_width/2),Point(self.deck_width-self.frame_lumber_width,y + self.frame_lumber_width/2),self.frame_lumber_height,0,"Joist"))

        #joists = [] #########################################################################################################################

        #
        #  Post
        #

        # 4 corners
        #self.deck_height_to_door + self.post_height_above_frame - self.pavers_house
        #  self.deckblock_height
        self.cleatable_dist=self.deck_height_to_door-self.frame_lumber_height
        #
        # This is the post length
        #
        max_post_height=self.post_height_above_frame+self.deck_height_to_door-self.frame_lumber_height+.5 # idk its .5 off
        if (self.pavers_house == True):
            if ((self.cleatable_dist-self.paver_height) > self.min_cleat_length):
                # ending is a paver
                ending="paver"
                post_height=max_post_height-self.paver_height
            else:
                # ending is concrete
                ending="concrete"
                post_height=max_post_height+self.concrete_depth
            top_left_post=Post(Point(self.frame_lumber_width, -self.frame_lumber_width),Point(self.post_width+self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            top_right_post=Post(Point(self.deck_width-self.frame_lumber_width-self.post_width, -self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            
        if ((self.cleatable_dist-self.deckblock_height) > self.min_cleat_length):
            # ending posts is a block
            ending="block"
            post_height=max_post_height-(self.deckblock_height-self.deckblock_post_offset)

        elif ((self.cleatable_dist-self.paver_height) > self.min_cleat_length):
            # ending is a paver
            ending="paver"
            post_height=max_post_height-self.paver_height
        else:
            # ending is concrete
            ending="concrete"
            post_height=max_post_height+self.concrete_depth

        bottom_left_post=Post(Point(self.frame_lumber_width, -self.deck_length+self.frame_lumber_width),Point(self.post_width+self.frame_lumber_width, -self.deck_length+self.frame_lumber_width+self.post_width),post_height,self.post_height_above_frame,"Post",ending)
        bottom_right_post=Post(Point(self.deck_width-self.frame_lumber_width-self.post_width, -self.deck_length+self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.deck_length+self.frame_lumber_width+self.post_width),post_height,self.post_height_above_frame,"Post",ending)
        if (self.pavers_house == False):
            top_left_post=Post(Point(self.frame_lumber_width, -self.frame_lumber_width),Point(self.post_width+self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            top_right_post=Post(Point(self.deck_width-self.frame_lumber_width-self.post_width, -self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            
        # If Ramp
        extra_post=[]   

        if self.deck_ramp:
            if self.ramp_connection_side == "Back":
                top_left_post = Post(
                    Point(self.frame_lumber_width, self.post_width),
                    Point(self.post_width + self.frame_lumber_width, 0),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )
                top_right_post = Post(
                    Point(
                        self.deck_width - self.frame_lumber_width - self.post_width,
                        self.post_width,
                    ),
                    Point(self.deck_width - self.frame_lumber_width, 0),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )

                if self.ramp_connection_offset == 0:
                    if self.ramp_connection_corner == "Back_Right":
                        ramp_post1 = Post(
                            Point(
                                top_right_post.top_left.x - self.ramp_width,
                                self.post_width,
                            ),
                            Point(
                                top_right_post.top_left.x - self.ramp_width + self.post_width,
                                0,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )
                    else:  # Back_Left
                        ramp_post1 = Post(
                            Point(
                                top_left_post.bottom_right.x + self.ramp_width,
                                self.post_width,
                            ),
                            Point(
                                top_left_post.bottom_right.x
                                + self.ramp_width
                                + self.post_width,
                                0,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )

                    extra_post.append(ramp_post1)

                else:
                    if self.ramp_connection_corner == "Back_Left":
                        ramp_post1 = Post(
                            Point(
                                self.ramp_connection_offset - self.post_width,
                                self.post_width,
                            ),
                            Point(self.ramp_connection_offset, 0),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(
                                self.ramp_connection_offset
                                - self.post_width
                                + self.ramp_width,
                                self.post_width,
                            ),
                            Point(
                                self.ramp_connection_offset + self.ramp_width,
                                0,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Back_Right
                        ramp_post1 = Post(
                            Point(
                                self.deck_width - self.ramp_connection_offset,
                                self.post_width,
                            ),
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                + self.post_width,
                                0,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                - self.ramp_width,
                                self.post_width,
                            ),
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                - self.ramp_width
                                + self.post_width,
                                0,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.extend((ramp_post1, ramp_post2))


            elif self.ramp_connection_side == "Front":
                front_y = -self.deck_length
                front_outer_y = -(self.deck_length + self.post_width)

                bottom_left_post = Post(
                    Point(self.frame_lumber_width, front_y),
                    Point(
                        self.post_width + self.frame_lumber_width,
                        front_outer_y,
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )
                bottom_right_post = Post(
                    Point(
                        self.deck_width
                        - self.frame_lumber_width
                        - self.post_width,
                        front_y,
                    ),
                    Point(
                        self.deck_width - self.frame_lumber_width,
                        front_outer_y,
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )

                if self.ramp_connection_offset == 0:
                    if self.ramp_connection_corner == "Front_Right":
                        ramp_post1 = Post(
                            Point(
                                bottom_right_post.top_left.x - self.ramp_width,
                                front_y,
                            ),
                            Point(
                                bottom_right_post.top_left.x
                                - self.ramp_width
                                + self.post_width,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )
                    else:  # Front_Left
                        ramp_post1 = Post(
                            Point(
                                bottom_left_post.bottom_right.x + self.ramp_width,
                                front_y,
                            ),
                            Point(
                                bottom_left_post.bottom_right.x
                                + self.ramp_width
                                + self.post_width,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )

                    extra_post.append(ramp_post1)

                else:
                    if self.ramp_connection_corner == "Front_Left":
                        ramp_post1 = Post(
                            Point(
                                self.ramp_connection_offset - self.post_width,
                                front_y,
                            ),
                            Point(
                                self.ramp_connection_offset,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(
                                self.ramp_connection_offset
                                - self.post_width
                                + self.ramp_width,
                                front_y,
                            ),
                            Point(
                                self.ramp_connection_offset + self.ramp_width,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Front_Right
                        ramp_post1 = Post(
                            Point(
                                self.deck_width - self.ramp_connection_offset,
                                front_y,
                            ),
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                + self.post_width,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                - self.ramp_width,
                                front_y,
                            ),
                            Point(
                                self.deck_width
                                - self.ramp_connection_offset
                                - self.ramp_width
                                + self.post_width,
                                front_outer_y,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.extend((ramp_post1, ramp_post2))


            elif self.ramp_connection_side == "Left":
                left_x = -self.post_width
                left_inner_x = 0

                top_left_post = Post(
                    Point(left_x, -self.frame_lumber_width),
                    Point(
                        left_inner_x,
                        -(self.post_width + self.frame_lumber_width),
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )
                bottom_left_post = Post(
                    Point(
                        left_x,
                        -(self.deck_length - self.post_width - self.frame_lumber_width),
                    ),
                    Point(
                        left_inner_x,
                        -(self.deck_length - self.frame_lumber_width),
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )

                if self.ramp_connection_offset == 0:
                    if self.ramp_connection_corner == "Left_Front":
                        ramp_post1 = Post(
                            Point(
                                left_x,
                                top_left_post.bottom_right.y - self.ramp_width,
                            ),
                            Point(
                                left_inner_x,
                                top_left_post.bottom_right.y
                                - self.ramp_width
                                - self.post_width,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Left_Back
                        ramp_post1 = Post(
                            Point(
                                left_x,
                                bottom_left_post.top_left.y + self.ramp_width,
                            ),
                            Point(
                                left_inner_x,
                                bottom_left_post.top_left.y
                                + self.ramp_width
                                + self.post_width,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.append(ramp_post1)

                else:
                    if self.ramp_connection_corner == "Left_Back":
                        # Offset is measured from the back edge toward the front.
                        first_y = -self.ramp_connection_offset + self.post_width
                        second_y = first_y - self.ramp_width

                        ramp_post1 = Post(
                            Point(left_x, first_y),
                            Point(left_inner_x, first_y - self.post_width),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(left_x, second_y),
                            Point(left_inner_x, second_y - self.post_width),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Left_Front
                        # Offset is measured from the front edge toward the back.
                        first_bottom_y = -(
                            self.deck_length - self.ramp_connection_offset + self.post_width
                        )
                        second_bottom_y = first_bottom_y + self.ramp_width

                        ramp_post1 = Post(
                            Point(left_x, first_bottom_y + self.post_width),
                            Point(left_inner_x, first_bottom_y),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(left_x, second_bottom_y + self.post_width),
                            Point(left_inner_x, second_bottom_y),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.extend((ramp_post1, ramp_post2))


            elif self.ramp_connection_side == "Right":
                right_x = self.deck_width
                right_outer_x = self.deck_width + self.post_width

                top_right_post = Post(
                    Point(right_x, -self.frame_lumber_width),
                    Point(
                        right_outer_x,
                        -(self.post_width + self.frame_lumber_width),
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )
                bottom_right_post = Post(
                    Point(
                        right_x,
                        -(self.deck_length - self.post_width - self.frame_lumber_width),
                    ),
                    Point(
                        right_outer_x,
                        -(self.deck_length - self.frame_lumber_width),
                    ),
                    post_height,
                    self.post_height_above_frame,
                    "Post",
                    ending,
                )

                if self.ramp_connection_offset == 0:
                    if self.ramp_connection_corner == "Right_Front":
                        ramp_post1 = Post(
                            Point(
                                right_x,
                                top_right_post.bottom_right.y - self.ramp_width,
                            ),
                            Point(
                                right_outer_x,
                                top_right_post.bottom_right.y
                                - self.ramp_width
                                - self.post_width,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Right_Back
                        ramp_post1 = Post(
                            Point(
                                right_x,
                                bottom_right_post.top_left.y + self.ramp_width,
                            ),
                            Point(
                                right_outer_x,
                                bottom_right_post.top_left.y
                                + self.ramp_width
                                + self.post_width,
                            ),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.append(ramp_post1)

                else:
                    if self.ramp_connection_corner == "Right_Back":
                        # Offset is measured from the back edge toward the front.
                        first_y = -self.ramp_connection_offset + self.post_width
                        second_y = first_y - self.ramp_width

                        ramp_post1 = Post(
                            Point(right_x, first_y),
                            Point(right_outer_x, first_y - self.post_width),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_post1",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(right_x, second_y),
                            Point(right_outer_x, second_y - self.post_width),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post2",
                            ending,
                        )
                    else:  # Right_Front
                        # Offset is measured from the front edge toward the back.
                        first_bottom_y = -(
                            self.deck_length - self.ramp_connection_offset + self.post_width
                        )
                        second_bottom_y = first_bottom_y + self.ramp_width

                        ramp_post1 = Post(
                            Point(right_x, first_bottom_y + self.post_width),
                            Point(right_outer_x, first_bottom_y),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_post2",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(right_x, second_bottom_y + self.post_width),
                            Point(right_outer_x, second_bottom_y),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_Post1",
                            ending,
                        )

                    extra_post.extend((ramp_post1, ramp_post2))

            else:
                print("Error: Ramp connection side not recognized")

        


        posts=[top_left_post,top_right_post,bottom_left_post,bottom_right_post]
        
        # Stairs posts
        # Stairs posts
        stair_posts = []

        if self.deck_stairs:
            for stair_name, stair in self.stairs_config_list.items():
                stair_width = stair["Stair_width"]
                stair_connection_side = stair["Stair_connection_side"]
                stair_connection_corner = stair["Stair_connection_corner"]
                stair_connection_offset = stair["Stair_connection_offset"]

                # Stair posts go outside when the stairs share a side with the ramp.
                # Otherwise, stair posts go inside the deck frame.
                place_outside_frame = (
                    self.ramp_connection_side == stair_connection_side
                )

                if stair_connection_side == "Back":
                    if place_outside_frame:
                        post_top_y = self.post_width
                        post_bottom_y = 0
                    else:
                        post_top_y = -self.frame_lumber_width
                        post_bottom_y = -(self.post_width+self.frame_lumber_width)

                    if stair_connection_corner == "Back_Left":
                        if stair_connection_offset == 0:
                            # Reuse the existing back-left corner post.
                            # Only create the post at the far side of the stairs.
                            post_x = (
                                self.frame_lumber_width
                                + self.post_width
                                + stair_width
                            )

                            stair_post1 = Post(
                                Point(post_x, post_top_y),
                                Point(
                                    post_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_x = (
                                stair_connection_offset - self.post_width
                            )
                            second_x = first_x + stair_width

                            stair_post1 = Post(
                                Point(first_x, post_top_y),
                                Point(
                                    first_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(second_x, post_top_y),
                                Point(
                                    second_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    elif stair_connection_corner == "Back_Right":
                        if stair_connection_offset == 0:
                            # Reuse the existing back-right corner post.
                            # Only create the post at the far side of the stairs.
                            post_x = (
                                self.deck_width
                                - self.frame_lumber_width
                                - self.post_width
                                - stair_width
                            )

                            stair_post1 = Post(
                                Point(post_x, post_top_y),
                                Point(
                                    post_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_x = (
                                self.deck_width
                                - stair_connection_offset
                            )
                            second_x = first_x - stair_width

                            stair_post1 = Post(
                                Point(first_x, post_top_y),
                                Point(
                                    first_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(second_x, post_top_y),
                                Point(
                                    second_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    else:
                        print(
                            "Error: Back stair corner not recognized:",
                            stair_connection_corner,
                        )


                elif stair_connection_side == "Front":
                    if place_outside_frame:
                        post_top_y = -self.deck_length
                        post_bottom_y = -(
                            self.deck_length + self.post_width
                        )
                    else:
                        post_top_y = -(
                            self.deck_length - self.post_width-self.frame_lumber_width
                        )
                        post_bottom_y = -self.deck_length+self.frame_lumber_width

                    if stair_connection_corner == "Front_Left":
                        if stair_connection_offset == 0:
                            # Reuse the existing front-left corner post.
                            post_x = (
                                self.frame_lumber_width
                                + self.post_width
                                + stair_width
                            )

                            stair_post1 = Post(
                                Point(post_x, post_top_y),
                                Point(
                                    post_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_x = (
                                stair_connection_offset - self.post_width
                            )
                            second_x = first_x + stair_width

                            stair_post1 = Post(
                                Point(first_x, post_top_y),
                                Point(
                                    first_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(second_x, post_top_y),
                                Point(
                                    second_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    elif stair_connection_corner == "Front_Right":
                        if stair_connection_offset == 0:
                            # Reuse the existing front-right corner post.
                            post_x = (
                                self.deck_width
                                - self.frame_lumber_width
                                - self.post_width
                                - stair_width
                            )

                            stair_post1 = Post(
                                Point(post_x, post_top_y),
                                Point(
                                    post_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_x = (
                                self.deck_width
                                - stair_connection_offset
                            )
                            second_x = first_x - stair_width

                            stair_post1 = Post(
                                Point(first_x, post_top_y),
                                Point(
                                    first_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(second_x, post_top_y),
                                Point(
                                    second_x + self.post_width,
                                    post_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    else:
                        print(
                            "Error: Front stair corner not recognized:",
                            stair_connection_corner,
                        )


                elif stair_connection_side == "Left":
                    if place_outside_frame:
                        post_left_x = -(self.post_width+self.frame_lumber_width)
                        post_right_x = self.frame_lumber_width
                    else:
                        post_left_x = self.frame_lumber_width
                        post_right_x = self.post_width+self.frame_lumber_width

                    if stair_connection_corner == "Left_Back":
                        if stair_connection_offset == 0:
                            # Reuse the existing left-back corner post.
                            post_top_y = -(
                                self.frame_lumber_width
                                + self.post_width
                                + stair_width
                            )

                            stair_post1 = Post(
                                Point(post_left_x, post_top_y),
                                Point(
                                    post_right_x,
                                    post_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_top_y = (
                                -stair_connection_offset
                                + self.post_width
                            )
                            second_top_y = first_top_y - stair_width

                            stair_post1 = Post(
                                Point(post_left_x, first_top_y),
                                Point(
                                    post_right_x,
                                    first_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(post_left_x, second_top_y),
                                Point(
                                    post_right_x,
                                    second_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    elif stair_connection_corner == "Left_Front":
                        if stair_connection_offset == 0:
                            # Reuse the existing left-front corner post.
                            post_top_y = -(
                                self.deck_length
                                - self.frame_lumber_width
                                - self.post_width
                                - stair_width
                            )

                            stair_post1 = Post(
                                Point(post_left_x, post_top_y),
                                Point(
                                    post_right_x,
                                    post_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_bottom_y = -(
                                self.deck_length
                                - stair_connection_offset
                                + self.post_width
                            )
                            first_top_y = (
                                first_bottom_y + self.post_width
                            )
                            second_top_y = first_top_y + stair_width

                            stair_post1 = Post(
                                Point(post_left_x, first_top_y),
                                Point(
                                    post_right_x,
                                    first_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(post_left_x, second_top_y),
                                Point(
                                    post_right_x,
                                    second_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    else:
                        print(
                            "Error: Left stair corner not recognized:",
                            stair_connection_corner,
                        )


                elif stair_connection_side == "Right":
                    if place_outside_frame:
                        post_left_x = self.deck_width  - self.post_width 
                        post_right_x = (
                            self.deck_width + self.post_width - self.frame_lumber_width
                        )
                    else:
                        post_left_x = (
                            self.deck_width - self.post_width - self.frame_lumber_width
                        )
                        post_right_x = self.deck_width - self.frame_lumber_width

                    if stair_connection_corner == "Right_Back":
                        if stair_connection_offset == 0:
                            # Reuse the existing right-back corner post.
                            post_top_y = -(
                                self.frame_lumber_width
                                + self.post_width
                                + stair_width
                            )

                            stair_post1 = Post(
                                Point(post_left_x, post_top_y),
                                Point(
                                    post_right_x,
                                    post_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_top_y = (
                                -stair_connection_offset
                                + self.post_width
                            )
                            second_top_y = first_top_y - stair_width

                            stair_post1 = Post(
                                Point(post_left_x, first_top_y),
                                Point(
                                    post_right_x,
                                    first_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(post_left_x, second_top_y),
                                Point(
                                    post_right_x,
                                    second_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    elif stair_connection_corner == "Right_Front":
                        if stair_connection_offset == 0:
                            # Reuse the existing right-front corner post.
                            post_top_y = -(
                                self.deck_length
                                - self.frame_lumber_width
                                - self.post_width
                                - stair_width
                            )

                            stair_post1 = Post(
                                Point(post_left_x, post_top_y),
                                Point(
                                    post_right_x,
                                    post_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.append(stair_post1)

                        else:
                            first_bottom_y = -(
                                self.deck_length
                                - stair_connection_offset
                                + self.post_width
                            )
                            first_top_y = (
                                first_bottom_y + self.post_width
                            )
                            second_top_y = first_top_y + stair_width

                            stair_post1 = Post(
                                Point(post_left_x, first_top_y),
                                Point(
                                    post_right_x,
                                    first_bottom_y,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post2",
                                ending,
                            )

                            stair_post2 = Post(
                                Point(post_left_x, second_top_y),
                                Point(
                                    post_right_x,
                                    second_top_y - self.post_width,
                                ),
                                post_height,
                                self.post_height_above_frame,
                                "Stair_Post1",
                                ending,
                            )

                            stair_posts.extend((stair_post1, stair_post2))

                    else:
                        print(
                            "Error: Right stair corner not recognized:",
                            stair_connection_corner,
                        )

                else:
                    print(
                        "Error: Stair connection side not recognized:",
                        stair_connection_side,
                    )

            extra_post.extend(stair_posts)


        # 12 or 16ft supports or BEAM
        beam_support_pairs = []


        posts.extend(extra_post)

        even_more_extra_posts = []
        beam_boxes=[]

        left_posts=[]
        right_posts=[]
        back_posts=[]
        front_posts=[]
        for post in posts:
            post_center_x = post.center.x
            post_center_y = post.center.y

            if post_center_x <= self.post_width+self.frame_lumber_width:
                left_posts.append(post)

            if post_center_x >= self.deck_width - self.post_width-self.frame_lumber_width:
                right_posts.append(post)

            if post_center_y >= -self.post_width+-self.frame_lumber_width:
                front_posts.append(post)

            if post_center_y <= -(self.deck_length - self.post_width-self.frame_lumber_width):
                back_posts.append(post)

        front_posts.sort(key=lambda post: post.center.x)
        back_posts.sort(key=lambda post: post.center.x)
        left_posts.sort(key=lambda post: post.center.y, reverse=True)
        right_posts.sort(key=lambda post: post.center.y, reverse=True)

        middle_support_post_height = self.deck_height_to_door-self.frame_lumber_height-self.paver_height-1# 1 inch for decking

        if(self.deck_width > self.max_span):
            # need support
            if (self.deck_width >= 192): # 16 ft check
                # support needed at 8ft
                
                # check Back
                back_support_exists = False
                front_support_exists = False
                for post in back_posts:
                    post_center_x = post.center.x
                    post_center_y = post.center.y

                    if abs(post_center_x - self.max_span) < 0.1:
                        back_support_exists = True
                        break

                for post in front_posts:
                    post_center_x = post.center.x
                    post_center_y = post.center.y

                    if abs(post_center_x - self.max_span) < 0.1:
                        front_support_exists = True
                        break

                if (front_support_exists == False):
                    front_support_post = Post(
                        Point(self.max_span - (self.post_width/2),front_posts[0].top_left.y),
                        Point(self.max_span + (self.post_width/2),front_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post",ending)
                    even_more_extra_posts.append(front_support_post)

                if (back_support_exists == False):
                    back_support_post = Post(
                        Point(self.max_span - (self.post_width/2),back_posts[0].top_left.y),
                        Point(self.max_span + (self.post_width/2),back_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post",ending)
                    even_more_extra_posts.append(back_support_post)
                if (self.deck_decking_orientation == "Length"):
                    # big daddy beam
                    
                    left_beam=Box(
                        Point(front_support_post.top_left.x-self.frame_lumber_width, front_support_post.top_left.y),
                        Point(back_support_post.bottom_right.x-self.post_width, back_support_post.bottom_right.y),self.frame_lumber_height,-self.frame_lumber_height,"beam"
                    )
                    right_beam=Box(
                        Point(front_support_post.top_left.x+self.frame_lumber_width+self.post_width, front_support_post.top_left.y),
                        Point(back_support_post.bottom_right.x, back_support_post.bottom_right.y),self.frame_lumber_height,-self.frame_lumber_height,"beam"
                    )
                    beam_boxes.append(left_beam)
                    beam_boxes.append(right_beam)

                    middle_support_post = Post(
                        Point(front_support_post.top_left.x, (front_support_post.top_left.y+back_support_post.bottom_right.y)/2-(self.post_width/2)),
                        Point(front_support_post.top_left.x+self.post_width, (front_support_post.top_left.y+back_support_post.bottom_right.y)/2+(self.post_width/2)),middle_support_post_height,-.25,"beam_post","Paver")
                    even_more_extra_posts.append(middle_support_post)
            else:
                #
                # Checks to see span between posts is greater than max span
                #
                last_post_x=0
                for post in back_posts:
                    post_center_x = post.center.x
                    post_center_y = post.center.y

                    if abs(last_post_x - post_center_x) > self.max_span:
                        # place post in middle
                        back_support_post = Post(
                            Point((last_post_x + post_center_x) / 2 - (self.post_width/2), post.top_left.y),
                            Point((last_post_x + post_center_x) / 2 + (self.post_width/2), post.bottom_right.y),post_height,self.post_height_above_frame,"post",ending
                        )
                        even_more_extra_posts.append(back_support_post)
                        back_posts.append(back_support_post)

                    last_post_x = post_center_x

                last_post_x=0
                for post in front_posts:
                    post_center_x = post.center.x
                    post_center_y = post.center.y

                    if abs(last_post_x - post_center_x) > self.max_span:
                        # place post in middle
                        front_support_post = Post(
                            Point((last_post_x + post_center_x) / 2 - (self.post_width/2), post.top_left.y),
                            Point((last_post_x + post_center_x) / 2 + (self.post_width/2), post.bottom_right.y),post_height,self.post_height_above_frame,"post",ending)
                        even_more_extra_posts.append(front_support_post)
                        front_posts.append(front_support_post)

                    last_post_x = post_center_x

                front_posts.sort(key=lambda post: post.center.x)
                back_posts.sort(key=lambda post: post.center.x)
                left_posts.sort(key=lambda post: post.center.y, reverse=True)
                right_posts.sort(key=lambda post: post.center.y, reverse=True)
                
                last_post_x=0
                if (self.deck_decking_orientation == "Length"):
                    """
                    # BEAM
                    # post needs to be picked, joists are long width, posts on length
                    # this is for saving like 4 dollar
                    # pain in the butt
                    # set to closest post to middle
                    # making it create default in middle

                    length_post=front_posts+back_posts

                    midpoint = self.deck_length / 2
                    closest_post = None
                    smallest_distance = float('inf')  # Start with an infinitely large distance

                    for post in length_post:
                        distance = abs(post.center.x - midpoint)
                        
                        if distance < smallest_distance:
                            smallest_distance = distance
                            closest_post = post
                    
                    front_has_beam_post=False
                    back_has_beam_post=False
                    for post in front_posts:
                        if post.center.x == closest_post.center.x:
                            front_has_beam_post=True
                            front_support_post = post
                    for post in back_posts:
                        if post.center.x == closest_post.center.x:
                            back_has_beam_post=True
                            back_support_post = post
                    print("Front has beam post:", front_has_beam_post)
                    print("Back has beam post:", back_has_beam_post)
                    
                    if not front_has_beam_post:
                        print("Adding front support post")
                        front_support_post = Post(
                            Point(closest_post.top_left.x, front_posts[0].top_left.y),
                            Point(closest_post.bottom_right.x, front_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post"
                        )
                        even_more_extra_posts.append(front_support_post)
                        front_posts.append(front_support_post)

                    if not back_has_beam_post:
                        print("Adding back support post")
                        back_support_post = Post(
                            Point(closest_post.top_left.x, back_posts[0].top_left.y),
                            Point(closest_post.bottom_right.x, back_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post"
                        )
                        even_more_extra_posts.append(back_support_post)
                        back_posts.append(back_support_post)
                    """

                     # big daddy beam

                    front_support_post = Post(
                        Point((self.deck_width/2), front_posts[0].top_left.y),
                            Point((self.deck_width/2)+self.post_width, front_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post",ending)
                    back_support_post = Post(
                                                Point((self.deck_width/2), back_posts[0].top_left.y),
                                                Point((self.deck_width/2)+self.post_width, back_posts[0].bottom_right.y),post_height,self.post_height_above_frame,"post",ending
                                            )
                    even_more_extra_posts.append(front_support_post)
                    even_more_extra_posts.append(back_support_post)
                    front_posts.append(front_support_post)
                    back_posts.append(back_support_post)

                    left_beam=Box(Point(front_support_post.top_left.x-self.frame_lumber_width, front_support_post.top_left.y),Point(back_support_post.bottom_right.x-self.post_width, back_support_post.bottom_right.y),self.frame_lumber_height,-self.frame_lumber_height,"beam")
                    right_beam=Box(Point(front_support_post.top_left.x+self.frame_lumber_width+self.post_width, front_support_post.top_left.y),Point(back_support_post.bottom_right.x, back_support_post.bottom_right.y),self.frame_lumber_height,-self.frame_lumber_height,"beam")

                    beam_boxes.append(left_beam)
                    beam_boxes.append(right_beam)
                                         
                    middle_support_post = Post(
                                Point(front_support_post.top_left.x, (front_support_post.top_left.y+back_support_post.bottom_right.y)/2-(self.post_width/2)),
                                Point(front_support_post.top_left.x+self.post_width, (front_support_post.top_left.y+back_support_post.bottom_right.y)/2+(self.post_width/2)),middle_support_post_height,-.25,"beam_post","Paver")
                    even_more_extra_posts.append(middle_support_post)                   
        
        if (self.deck_length > self.max_span):
            # need support along length (Y axis)
            if (self.deck_length >= 192):  # 16 ft check
                # support needed at -8ft (-self.max_span)
                target_y = -self.max_span

                left_support_exists = False
                right_support_exists = False
                left_support_post = None
                right_support_post = None

                for post in left_posts:
                    if abs(post.center.y - target_y) < 0.1:
                        left_support_exists = True
                        left_support_post = post
                        break

                for post in right_posts:
                    if abs(post.center.y - target_y) < 0.1:
                        right_support_exists = True
                        right_support_post = post
                        break

                if not left_support_exists:
                    left_support_post = Post(
                        Point(left_posts[0].top_left.x, target_y + (self.post_width / 2)),
                        Point(left_posts[0].bottom_right.x, target_y - (self.post_width / 2)),
                        post_height,
                        self.post_height_above_frame,
                        "post",
                        ending,
                    )
                    even_more_extra_posts.append(left_support_post)

                if not right_support_exists:
                    right_support_post = Post(
                        Point(right_posts[0].top_left.x, target_y + (self.post_width / 2)),
                        Point(right_posts[0].bottom_right.x, target_y - (self.post_width / 2)),
                        post_height,
                        self.post_height_above_frame,
                        "post",
                        ending,
                    )
                    even_more_extra_posts.append(right_support_post)

                if (self.deck_decking_orientation == "Width"):
                    # Horizontal beam running left-to-right at -self.max_span
                    top_beam = Box(
                        Point(left_support_post.top_left.x, left_support_post.top_left.y + self.frame_lumber_width),
                        Point(right_support_post.bottom_right.x, left_support_post.top_left.y),
                        self.frame_lumber_height,
                        -self.frame_lumber_height,
                        "beam",
                    )
                    bottom_beam = Box(
                        Point(left_support_post.top_left.x, left_support_post.bottom_right.y),
                        Point(right_support_post.bottom_right.x, left_support_post.bottom_right.y - self.frame_lumber_width),
                        self.frame_lumber_height,
                        -self.frame_lumber_height,
                        "beam",
                    )
                    beam_boxes.append(top_beam)
                    beam_boxes.append(bottom_beam)

                    mid_x = (left_support_post.top_left.x + right_support_post.bottom_right.x) / 2
                    middle_support_post = Post(
                        Point(mid_x - (self.post_width / 2), left_support_post.top_left.y),
                        Point(mid_x + (self.post_width / 2), left_support_post.bottom_right.y),
                        middle_support_post_height,
                        -.25,
                        "beam_post",
                        "Paver",
                    )
                    even_more_extra_posts.append(middle_support_post)

            else:
                # Checks to see if span between posts along Y is greater than max span
                last_post_y = 0
                for post in left_posts:
                    post_center_y = post.center.y
                    if abs(last_post_y - post_center_y) > self.max_span:
                        mid_y = (last_post_y + post_center_y) / 2
                        left_support_post = Post(
                            Point(post.top_left.x, mid_y + (self.post_width / 2)),
                            Point(post.bottom_right.x, mid_y - (self.post_width / 2)),
                            post_height,
                            self.post_height_above_frame,
                            "post", ending
                        )
                        even_more_extra_posts.append(left_support_post)
                        left_posts.append(left_support_post)
                    last_post_y = post_center_y

                last_post_y = 0
                for post in right_posts:
                    post_center_y = post.center.y
                    if abs(last_post_y - post_center_y) > self.max_span:
                        mid_y = (last_post_y + post_center_y) / 2
                        right_support_post = Post(
                            Point(post.top_left.x, mid_y + (self.post_width / 2)),
                            Point(post.bottom_right.x, mid_y - (self.post_width / 2)),
                            post_height,
                            self.post_height_above_frame,
                            "post", ending
                        )
                        even_more_extra_posts.append(right_support_post)
                        right_posts.append(right_support_post)
                    last_post_y = post_center_y

                front_posts.sort(key=lambda post: post.center.x)
                back_posts.sort(key=lambda post: post.center.x)
                left_posts.sort(key=lambda post: post.center.y, reverse=True)
                right_posts.sort(key=lambda post: post.center.y, reverse=True)

                if (self.deck_decking_orientation == "Width"):
                    mid_y = -(self.deck_length / 2)
                    left_support_post = Post(
                        Point(left_posts[0].top_left.x, mid_y + (self.post_width / 2)),
                        Point(left_posts[0].bottom_right.x, mid_y - (self.post_width / 2)),
                        post_height,
                        self.post_height_above_frame,
                        "post", ending
                    )
                    right_support_post = Post(
                        Point(right_posts[0].top_left.x, mid_y + (self.post_width / 2)),
                        Point(right_posts[0].bottom_right.x, mid_y - (self.post_width / 2)),
                        post_height,
                        self.post_height_above_frame,
                        "post", ending
                    )
                    even_more_extra_posts.append(left_support_post)
                    even_more_extra_posts.append(right_support_post)
                    left_posts.append(left_support_post)
                    right_posts.append(right_support_post)

                    top_beam = Box(
                        Point(left_support_post.top_left.x, left_support_post.top_left.y + self.frame_lumber_width),
                        Point(right_support_post.bottom_right.x, left_support_post.top_left.y),
                        self.frame_lumber_height,
                        -self.frame_lumber_height,
                        "beam",
                    )
                    bottom_beam = Box(
                        Point(left_support_post.top_left.x, left_support_post.bottom_right.y),
                        Point(right_support_post.bottom_right.x, left_support_post.bottom_right.y - self.frame_lumber_width),
                        self.frame_lumber_height,
                        -self.frame_lumber_height,
                        "beam",
                    )
                    beam_boxes.append(top_beam)
                    beam_boxes.append(bottom_beam)

                    mid_x = (left_support_post.top_left.x + right_support_post.bottom_right.x) / 2
                    middle_support_post = Post(
                        Point(mid_x - (self.post_width / 2), left_support_post.top_left.y),
                        Point(mid_x + (self.post_width / 2), left_support_post.bottom_right.y),
                        middle_support_post_height,
                        -.25,
                        "beam_post",
                        "Paver",
                    )
                    even_more_extra_posts.append(middle_support_post)

        



        # Stairs
        #self.stair_run
        self.stair_rise=0
        max_riser_height=7.75
        # Rise needs to be caluated, num of steps
        #

        num_risers = math.ceil(self.deck_height_to_door / max_riser_height)
        riser_height = self.deck_height_to_door / num_risers
        num_treads = num_risers - 1
        total_run = num_treads * self.stair_run

        #STAIRSIBNSNSS



        
        # posts audit, check heights -> where do hand rails need to be in what way

        print("\n"* 10)
        posts.extend(even_more_extra_posts)

        for post in posts:
            print(post)
        print("\n"* 10)
        left_posts=[]
        right_posts=[]
        back_posts=[]
        front_posts=[]
        for post in posts:
            post_center_x = post.center.x
            post_center_y = post.center.y

            if post_center_x <= self.post_width+self.frame_lumber_width:
                left_posts.append(post)

            if post_center_x >= self.deck_width - self.post_width-self.frame_lumber_width:
                right_posts.append(post)

            if post_center_y >= -self.post_width+-self.frame_lumber_width:
                front_posts.append(post)

            if post_center_y <= -(self.deck_length - self.post_width-self.frame_lumber_width):
                back_posts.append(post)

        front_posts.sort(key=lambda post: post.center.x)
        back_posts.sort(key=lambda post: post.center.x)
        left_posts.sort(key=lambda post: post.center.y, reverse=True)
        right_posts.sort(key=lambda post: post.center.y, reverse=True)
        

        # cleat
        """
                    back_frame=Box(Point(0, 0),Point(self.deck_width, -self.frame_lumber_width),self.frame_lumber_height,0,"Frame")
            front_frame=Box(Point(0, -self.deck_length+self.frame_lumber_width),Point(self.deck_width, -self.deck_length),self.frame_lumber_height,0,"Frame")
            # 3 inch short
            left_frame=Box(Point(0, -self.frame_lumber_width),Point(self.frame_lumber_width, -self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Frame")
            right_frame=Box(Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width),Point(self.deck_width, -self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Frame")

        """
        cleats = []
        for post in front_posts:
            # back_frame
            cleat_dist = post.height - self.post_height_above_frame
            cleat_height = -self.frame_lumber_height - self.decking_lumber_height  # decking

            if abs(back_frame.top_left.y - post.top_left.y) == 1.5:
                top_y = back_frame.top_left.y
                top_x = post.top_left.x

                bottom_y = back_frame.top_left.y - self.frame_lumber_width
                bottom_x = post.top_right.x
            else:
                top_y = post.bottom_left.y
                top_x = post.bottom_left.x

                bottom_y = top_y - self.frame_lumber_width
                bottom_x = post.top_right.x

            if top_x >= back_frame.top_left.x and bottom_x <= back_frame.top_right.x:
                cleat = Box(Point(top_x, top_y), Point(bottom_x, bottom_y), cleat_dist, cleat_height, "Cleat")
                cleats.append(cleat)
        
        for post in back_posts:
            # front_frame
            cleat_dist = post.height - self.post_height_above_frame
            cleat_height = -self.frame_lumber_height - self.decking_lumber_height  # decking

            top_x = post.bottom_left.x
            bottom_x = post.bottom_right.x
            print("aiiiiiiiiiiiiiiiiiiiii"+str(post.bottom_left.y - front_frame.bottom_left.y))
            if abs(post.bottom_left.y - front_frame.bottom_left.y) == 5 or abs(post.bottom_left.y - front_frame.bottom_left.y) == 1.5:
                bottom_y = front_frame.bottom_left.y + self.frame_lumber_width
                top_y = bottom_y - self.frame_lumber_width
            else:
                bottom_y = post.top_left.y
                top_y = bottom_y +self.frame_lumber_width

            # Check overlap with front_frame along X instead of strict containment
            overlaps_x = bottom_x >= front_frame.top_left.x and top_x <= front_frame.top_right.x
            if True:  # temporary check: remove `or True` once X coordinates are confirmed
                cleat = Box(Point(top_x, top_y), Point(bottom_x, bottom_y), cleat_dist, cleat_height, "Cleat")
                cleats.append(cleat)

        for post in right_posts:
            # right_frame
            cleat_dist = post.height - self.post_height_above_frame
            cleat_height = -self.frame_lumber_height - self.decking_lumber_height  # decking

            if abs(post.top_right.x - right_frame.top_right.x) == 1.5:
                top_x = right_frame.top_right.x
                top_y = post.top_right.y

                bottom_x = top_x - self.frame_lumber_width
                bottom_y = post.bottom_right.y
            else:
                top_x = post.top_right.x
                top_y = post.top_right.y

                bottom_x = top_x - self.frame_lumber_width
                bottom_y = post.bottom_right.y

            if bottom_y >= right_frame.bottom_left.y and top_y <= right_frame.top_left.y:
                cleat = Box(Point(top_x, top_y), Point(bottom_x, bottom_y), cleat_dist, cleat_height, "Cleat")
                cleats.append(cleat)

        for post in left_posts:
            # left_frame
            cleat_dist = post.height - self.post_height_above_frame
            cleat_height = -self.frame_lumber_height - self.decking_lumber_height  # decking

            if abs(left_frame.top_left.x - post.top_left.x) == 1.5:
                bottom_x = left_frame.top_left.x
                top_y = post.top_left.y

                top_x = bottom_x + self.frame_lumber_width
                bottom_y = post.bottom_left.y
            else:
                bottom_x = post.top_right.x
                top_y = post.top_left.y

                top_x = post.top_right.x + self.frame_lumber_width
                bottom_y = post.bottom_left.y

            if bottom_y >= left_frame.bottom_left.y and top_y <= left_frame.top_left.y:
                cleat = Box(Point(top_x, top_y), Point(bottom_x, bottom_y), cleat_dist, cleat_height, "Cleat")
                cleats.append(cleat)
                
                

            # ID peorpouse
            # - corner,side,stair_out,ramp_angled,beam_middle_support

            # set height
            # set all "tall posts to a list"

            
        
        # is there a side/sides where there are no hand rails,
        """
        If is a side where there are no hand rails any posts in the middle will be cut at the frame height
        All other posts related to the deck will be cut at the hand rail height, relitive to the frame

        Posts that need angles cut on them will be ramp connections that are a perpendicular angle
        Bottom stair posts will need to be cut at the slope of hand rails, top one will be flat
        """
        

        # hand rails
        
        # for post in tall posts
        # is normal?, ramp, what do its ends look like for the deck board,
    
        #front_has_hole=has_match = any("Ramp" in obj.id or "Stair" in obj.id for obj in front_posts)
        #back_has_hole=has_match = any("Ramp" in post.id or "Stair" in post.id for post in back_posts)
        #left_has_hole=has_match = any("Ramp" in post.id or "Stair" in post.id for post in left_posts)
        #right_has_hole=has_match = any("Ramp" in post.id or "Stair" in post.id for post in left_posts)

        # priority order
        # 1234

        print(back_posts)
        front_hand_rails=[]
        back_hand_rails=[]
        left_hand_rails=[]
        right_hand_rails=[]
        # left_frame,right_frame,back_frame,front_frame
        weird_handrail_for_ramp=False
        for i, post in enumerate(front_posts):
            # get all post Ys
            post_bottom_y = min(post.bottom_left.y, post.bottom_right.y)
            top_rail_top_y = post_bottom_y - self.handrail_board_width
            top_rail_bottom_y = post_bottom_y

            past_hole=False
            current_hole=False
            next_hole=False

            past_post=front_posts[i-1] if i > 0 else False
            current_post=front_posts[i]
            next_post=front_posts[i+1] if i < len(front_posts)-1 else False

            if past_post != False:
                if past_post.id == "Ramp_Post1" or past_post.id == "Stair_Post1":
                    past_hole="Starting"
                elif past_post.id == "Ramp_Post2" or past_post.id == "Stair_Post2":
                    past_hole="Ending"
                else:
                    past_hole=False


            if current_post.id == "Ramp_Post1" or current_post.id == "Stair_Post1":
                current_hole="Starting"
            elif current_post.id == "Ramp_Post2" or current_post.id == "Stair_Post2":
                current_hole="Ending"
            else:
                current_hole=False

            if next_post != False:
                if next_post.id == "Ramp_Post1" or next_post.id == "Stair_Post1":
                    next_hole="Starting"
                elif next_post.id == "Ramp_Post2" or next_post.id == "Stair_Post2":
                    next_hole="Ending"
                else:
                    next_hole=False

            print(past_hole, current_hole, next_hole)
            # Solve
            if (next_post == False):
                # last post
                if (past_hole == False or past_hole == "Ending"):
                    # connect last post to end post
                    front_hand_rails[-1]=Box(Point(front_hand_rails[-1].bottom_left.x,top_rail_top_y),Point(post.bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"front_handrail_temp")
                elif (past_hole != "Starting"):
                    # Hole to end
                    pass
                

            elif (past_post == False):
                # first post
                if (current_hole == "Starting" or next_hole == "Ending"):
                    # first post go to hole
                    pass
                else:
                    # first to next post
                    front_hand_rails.append(Box(Point(post.bottom_left.x,top_rail_top_y),Point(front_posts[i+1].bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"front_handrail_temp"))

            else:
                # middle posts
                if (current_hole == "Starting" or next_hole == "Ending"):
                    # hole to hole
                    pass
                else:
                    # post to post
                    front_hand_rails.append(Box(Point(post.bottom_left.x,top_rail_top_y),Point(front_posts[i+1].bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"front_handrail_temp"))
        
        for i, post in enumerate(back_posts):
            # get all post Ys
            post_top_y = max(post.top_left.y, post.bottom_right.y)
            top_rail_top_y = post_top_y + self.handrail_board_width
            top_rail_bottom_y = post_top_y
            

            past_hole=False
            current_hole=False
            next_hole=False

            past_post=back_posts[i-1] if i > 0 else False
            current_post=back_posts[i]
            next_post=back_posts[i+1] if i < len(back_posts)-1 else False

            if past_post != False:
                if past_post.id == "Ramp_Post1" or past_post.id == "Stair_Post1":
                    past_hole="Starting"
                elif past_post.id == "Ramp_Post2" or past_post.id == "Stair_Post2":
                    past_hole="Ending"
                else:
                    past_hole=False


            if current_post.id == "Ramp_Post1" or current_post.id == "Stair_Post1":
                current_hole="Starting"
            elif current_post.id == "Ramp_Post2" or current_post.id == "Stair_Post2":
                current_hole="Ending"
            else:
                current_hole=False

            if next_post != False:
                if next_post.id == "Ramp_Post1" or next_post.id == "Stair_Post1":
                    next_hole="Starting"
                elif next_post.id == "Ramp_Post2" or next_post.id == "Stair_Post2":
                    next_hole="Ending"
                else:
                    next_hole=False

            print(past_hole, current_hole, next_hole)
            # Solve
            if (next_post == False):
                # last post
                if (past_hole == False or past_hole == "Ending"):
                    # connect last post to end post
                    back_hand_rails[-1]=Box(Point(back_hand_rails[-1].bottom_left.x,top_rail_top_y),Point(post.bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"back_handrail_temp")
                elif (past_hole != "Starting"):
                    # Hole to end
                    pass
                

            elif (past_post == False):
                # first post
                if (current_hole == "Starting" or next_hole == "Ending"):
                    # first post go to hole
                    pass
                else:
                    # first to next post
                    back_hand_rails.append(Box(Point(post.bottom_left.x,top_rail_top_y),Point(back_posts[i+1].bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"back_handrail_temp"))

            else:
                # middle posts
                if (current_hole == "Starting" or next_hole == "Ending"):
                    # hole to hole
                    pass
                else:
                    # post to post
                    back_hand_rails.append(Box(Point(post.bottom_left.x,top_rail_top_y),Point(back_posts[i+1].bottom_right.x,top_rail_bottom_y),self.handrail_board_height,self.top_handrail_Z,"back_handrail_temp"))
        
        for i, post in enumerate(left_posts):
            # get all post Xs
            post_right_x = max(post.top_left.x, post.bottom_right.x)
            top_rail_left_x = post_right_x
            top_rail_right_x = post_right_x + self.handrail_board_width

            past_hole = False
            current_hole = False
            next_hole = False

            past_post = left_posts[i - 1] if i > 0 else False
            current_post = left_posts[i]
            next_post = left_posts[i + 1] if i < len(left_posts) - 1 else False

            if past_post != False:
                if past_post.id == "Ramp_Post1" or past_post.id == "Stair_Post1":
                    past_hole = "Starting"
                elif past_post.id == "Ramp_Post2" or past_post.id == "Stair_Post2":
                    past_hole = "Ending"
                else:
                    past_hole = False

            if current_post.id == "Ramp_Post1" or current_post.id == "Stair_Post1":
                current_hole = "Starting"
            elif current_post.id == "Ramp_Post2" or current_post.id == "Stair_Post2":
                current_hole = "Ending"
            else:
                current_hole = False

            if next_post != False:
                if next_post.id == "Ramp_Post1" or next_post.id == "Stair_Post1":
                    next_hole = "Starting"
                elif next_post.id == "Ramp_Post2" or next_post.id == "Stair_Post2":
                    next_hole = "Ending"
                else:
                    next_hole = False

            print(past_hole, current_hole, next_hole)
            # Solve
            if next_post == False:
                # last post
                if (past_hole == False or past_hole == "Ending") and left_hand_rails:
                    # connect last post to end post
                    last_rail = left_hand_rails[-1]
                    post_bottom_y = min(post.top_left.y, post.bottom_right.y)
                    left_hand_rails[-1] = Box(
                        Point(top_rail_left_x, last_rail.top_left.y),
                        Point(top_rail_right_x, post_bottom_y),
                        self.handrail_board_height,
                        self.top_handrail_Z,
                        "left_handrail_temp",
                    )
                elif past_hole != "Starting":
                    # Hole to end
                    pass

            elif past_post == False:
                # first post
                if current_hole == "Starting" or next_hole == "Ending":
                    # first post go to hole
                    pass
                else:
                    # first to next post
                    curr_top_y = max(post.top_left.y, post.bottom_right.y)
                    next_bottom_y = min(next_post.top_left.y, next_post.bottom_right.y)
                    left_hand_rails.append(
                        Box(
                            Point(top_rail_left_x, curr_top_y),
                            Point(top_rail_right_x, next_bottom_y),
                            self.handrail_board_height,
                            self.top_handrail_Z,
                            "left_handrail_temp",
                        )
                    )

            else:
                # middle posts
                if current_hole == "Starting" or next_hole == "Ending":
                    # hole to hole
                    pass
                else:
                    # post to post
                    curr_top_y = max(post.top_left.y, post.bottom_right.y)
                    next_bottom_y = min(next_post.top_left.y, next_post.bottom_right.y)
                    left_hand_rails.append(
                        Box(
                            Point(top_rail_left_x, curr_top_y),
                            Point(top_rail_right_x, next_bottom_y),
                            self.handrail_board_height,
                            self.top_handrail_Z,
                            "left_handrail_temp",
                        )
                    )
        for i, post in enumerate(right_posts):
            # get all post Xs
            post_left_x = min(post.top_left.x, post.bottom_right.x)
            top_rail_left_x = post_left_x - self.handrail_board_width
            top_rail_right_x = post_left_x

            past_hole = False
            current_hole = False
            next_hole = False

            past_post = right_posts[i - 1] if i > 0 else False
            current_post = right_posts[i]
            next_post = right_posts[i + 1] if i < len(right_posts) - 1 else False

            if past_post != False:
                if past_post.id == "Ramp_Post1" or past_post.id == "Stair_Post1":
                    past_hole = "Starting"
                elif past_post.id == "Ramp_Post2" or past_post.id == "Stair_Post2":
                    past_hole = "Ending"
                else:
                    past_hole = False

            if current_post.id == "Ramp_Post1" or current_post.id == "Stair_Post1":
                current_hole = "Starting"
            elif current_post.id == "Ramp_Post2" or current_post.id == "Stair_Post2":
                current_hole = "Ending"
            else:
                current_hole = False

            if next_post != False:
                if next_post.id == "Ramp_Post1" or next_post.id == "Stair_Post1":
                    next_hole = "Starting"
                elif next_post.id == "Ramp_Post2" or next_post.id == "Stair_Post2":
                    next_hole = "Ending"
                else:
                    next_hole = False

            print(past_hole, current_hole, next_hole)
            # Solve
            if next_post == False:
                # last post
                if (past_hole == False or past_hole == "Ending") and right_hand_rails:
                    # connect last post to end post
                    last_rail = right_hand_rails[-1]
                    post_bottom_y = min(post.top_left.y, post.bottom_right.y)
                    right_hand_rails[-1] = Box(
                        Point(top_rail_left_x, last_rail.top_left.y),
                        Point(top_rail_right_x, post_bottom_y),
                        self.handrail_board_height,
                        self.top_handrail_Z,
                        "right_handrail_temp",
                    )
                elif past_hole != "Starting":
                    # Hole to end
                    pass

            elif past_post == False:
                # first post
                if current_hole == "Starting" or next_hole == "Ending":
                    # first post go to hole
                    pass
                else:
                    # first to next post
                    curr_top_y = max(post.top_left.y, post.bottom_right.y)
                    next_bottom_y = min(next_post.top_left.y, next_post.bottom_right.y)
                    right_hand_rails.append(
                        Box(
                            Point(top_rail_left_x, curr_top_y),
                            Point(top_rail_right_x, next_bottom_y),
                            self.handrail_board_height,
                            self.top_handrail_Z,
                            "right_handrail_temp",
                        )
                    )

            else:
                # middle posts
                if current_hole == "Starting" or next_hole == "Ending":
                    # hole to hole
                    pass
                else:
                    # post to post
                    curr_top_y = max(post.top_left.y, post.bottom_right.y)
                    next_bottom_y = min(next_post.top_left.y, next_post.bottom_right.y)
                    right_hand_rails.append(
                        Box(
                            Point(top_rail_left_x, curr_top_y),
                            Point(top_rail_right_x, next_bottom_y),
                            self.handrail_board_height,
                            self.top_handrail_Z,
                            "right_handrail_temp",
                        )
                    )

        # hand rail CRAZYYYYYYYYYYYYYYYYYYYYYY TIME
        # parse
        #self.no_handrail_side
        for side in self.no_handrail_side:
            if side == "Front":
                front_hand_rails = []
                for i, post in enumerate(front_posts):
                    front_posts[i] = Post(
                        Point(post.top_left.x, post.top_left.y),
                        Point(post.bottom_right.x, post.bottom_right.y),
                        post.height - self.post_height_above_frame+self.frame_lumber_height,
                        5.5,
                        "post_short",post.ending
                    )
            elif side == "Back":
                back_hand_rails = []
            elif side == "Left":
                left_hand_rails = []
            elif side == "Right":
                right_hand_rails = []


        


        # deckin

        # for deck in decking, create, last one
        print(front_hand_rails)
        print("LIIBBERTY")



        final_posts=[]
        #final_posts.extend(even_more_extra_posts)
        #final_posts.extend
        for post in even_more_extra_posts:
            if post.id == "beam_post":
                final_posts.append(post)

        #final_posts.extend(extra_post)
        final_posts.extend(front_posts)
        final_posts.extend(back_posts)
        final_posts.extend(left_posts)
        final_posts.extend(right_posts)

        frame.extend(beam_boxes)
        frame.extend(cleats)

        frame.extend(back_hand_rails)
        frame.extend(front_hand_rails)
        frame.extend(left_hand_rails)
        frame.extend(right_hand_rails)
                
                    
        

        # changes to joist from posts

        # hand rails

        # compute all and compare changes

        frame.extend(joists)
        frame.extend(final_posts)
        
        for i in range(len(frame)):
            print(frame[i])
            self.make_block(frame[i])

        self.draw_parts(frame)
        #print(frame)
    

    """
    def make_connection(self,box1,box2,given_offsetX=0,given_offsetY=0,given_offsetZ=0):

        self.make_block(box1,box1.height,box1.id)
        self.make_block(box2,box2.height,box2.id)

        left1   = box1.top_left.x
        top1  = box1.top_left.y
        right1    = box1.bottom_right.x
        bottom1 = box1.bottom_right.y

        left2   = box2.top_left.x
        top2 = box2.top_left.y
        right2    = box2.bottom_right.x
        bottom2 = box2.bottom_right.y

        middle_length_1=(top1-bottom1)/2
        print(
        f"box1: left={left1}, right={right1}, top={top1}, bottom={bottom1}\n"
        f"box2: left={left2}, right={right2}, top={top2}, bottom={bottom2}"
        )
        # Check connecting sides
        if (left1==right2):
            None
        elif (right1==left2):
            print("Connecting right to left")
            box1_face="Face4"
            box2_face="Face2"

            Xoffset= top2-middle_length_1 #might not be X lol
            print(middle_length_1,Xoffset)
    """

    def make_set_deck_block(self, post: Post):
        if post.ending != "block":
            # safety check
            return None

        scale = 25.4

        # Dimensions in inches
        base_w = 11.0
        base_l = 11.0
        top_w = 8.5
        top_l = 8.5
        height = 7.0
        slot_w = 1.5
        post_size = 3.5
        slot_depth = 2.75

        # 1. Build tapered frustum body centered at (0, 0)
        def rect_wire(w, l, z_mm):
            hw, hl = (w * scale) / 2.0, (l * scale) / 2.0
            pts = [
                FreeCAD.Vector(-hw, -hl, z_mm),
                FreeCAD.Vector(hw, -hl, z_mm),
                FreeCAD.Vector(hw, hl, z_mm),
                FreeCAD.Vector(-hw, hl, z_mm),
            ]
            return Part.makePolygon(pts + [pts[0]])

        block = Part.makeLoft(
            [rect_wire(base_w, base_l, 0.0), rect_wire(top_w, top_l, height * scale)],
            True,
            True,
        )

        # 2. Cut 1.5" cross slots and 3.5" center post pocket
        cut_z = (height - slot_depth) * scale
        cut_h = (slot_depth + 1.0) * scale
        span = (max(base_w, base_l) + 2.0) * scale

        slot_x = Part.makeBox(
            span, slot_w * scale, cut_h,
            FreeCAD.Vector(-span / 2.0, -(slot_w * scale) / 2.0, cut_z),
        )
        slot_y = Part.makeBox(
            slot_w * scale, span, cut_h,
            FreeCAD.Vector(-(slot_w * scale) / 2.0, -span / 2.0, cut_z),
        )
        pocket = Part.makeBox(
            post_size * scale, post_size * scale, cut_h,
            FreeCAD.Vector(-(post_size * scale) / 2.0, -(post_size * scale) / 2.0, cut_z),
        )

        deck_block = block.cut(slot_x).cut(slot_y).cut(pocket)

        # 3. Position at the bottom end of the post (matching make_block's Post Z math)
        cx = post.center.x * scale
        cy = post.center.y * scale
        post_bottom_z = self.frame_lumber_height + (post.z * scale) - (post.height * scale)
        block_z = post_bottom_z - cut_z

        deck_block.translate(FreeCAD.Vector(cx, cy, block_z))

        # 4. Add to the same FreeCAD group as the post
        group_id = "test" if post.id is None else post.id
        group = doc.getObject(group_id)
        if group is None:
            group = doc.addObject("App::DocumentObjectGroup", group_id)

        obj = doc.addObject("Part::Feature", f"{group_id}_DeckBlock")
        obj.Shape = deck_block
        group.addObject(obj)

        doc.recompute()
        return obj

        

    def make_set_paver(self, post: Post):

        scale = 25.4

        # Dimensions in inches
        width = 12.0
        length = 12.0
        height = 1.5
        bevel = 0.125  # slight top edge chamfer

        w_mm = width * scale
        l_mm = length * scale
        h_mm = height * scale

        # 1. Create paver centered at (0, 0) on the XY plane
        paver = Part.makeBox(
            w_mm,
            l_mm,
            h_mm,
            FreeCAD.Vector(-w_mm / 2.0, -l_mm / 2.0, 0.0),
        )

        # Slightly chamfer the 4 top edges to match a concrete paver
        top_edges = [
            e for e in paver.Edges
            if all(abs(v.Z - h_mm) < 1e-6 for v in e.Vertexes)
        ]
        if top_edges:
            paver = paver.makeChamfer(bevel * scale, top_edges)

        # 2. Position paver directly under the bottom of the post
        #    (matches make_block's Post Z math)
        cx = post.center.x * scale
        cy = post.center.y * scale
        post_bottom_z = self.frame_lumber_height + (post.z * scale) - (post.height * scale)
        paver_z = post_bottom_z - h_mm

        paver.translate(FreeCAD.Vector(cx, cy, paver_z))

        # 3. Add to the same FreeCAD group as the post
        group_id = "test" if post.id is None else post.id
        group = doc.getObject(group_id)
        if group is None:
            group = doc.addObject("App::DocumentObjectGroup", group_id)

        obj = doc.addObject("Part::Feature", f"{group_id}_Paver")
        obj.Shape = paver
        group.addObject(obj)

        doc.recompute()
        return obj
            


    def make_block(self, box, is_deck_board=False):

        x_min = min(box.top_left.x, box.bottom_right.x)
        y_min = min(box.top_left.y, box.bottom_right.y)

        z=box.z

        width = abs(box.bottom_right.x - box.top_left.x)
        depth = abs(box.bottom_right.y - box.top_left.y)
        height = box.height

        
        if box.id == None:
            # ERROR
            id="test"
        else:
            id=box.id

        if (height == 0):
            # ERROR
            height = .5

        if (depth == 0):
            # ERROR
            depth = .5


        print(
    f"{id}: "
    f"x={x_min}, "
    f"y={y_min}, "
    f"w={width}, "
    f"d={depth}, "
    f"h={height}"
        )
        scale=25.4
        # Scale
        width *= scale
        depth *= scale
        height *= scale
        x_min *= scale
        y_min *= scale
        z *= scale

        
        block = Part.makeBox(
            width,
            depth,
            height
        )
        print(x_min,y_min,z)
        if (not isinstance(z, (int, float))):
            z=-90
            
        if isinstance(box, Post):
            if box.id == "post_short":
                block.translate(
                    FreeCAD.Vector(
                        x_min,
                        y_min,
                        -(height-z)
                    )
                )
            else:
                block.translate(
                    FreeCAD.Vector(
                    x_min,
                        y_min,
                        ((self.frame_lumber_height+z)-height)
                        )
                )
            if box.ending == "block":
                self.make_set_deck_block(box)
            elif box.ending == "paver" or box.ending == "Paver":
                self.make_set_paver(box)
            
        else:
            if box.id == "Cleat":
                block.translate(
                    FreeCAD.Vector(
                        x_min,
                        y_min,
                        -height
                    )
                )
            else:

                block.translate(
                    FreeCAD.Vector(
                        x_min,
                        y_min,
                        z
                    )
            )

        group = doc.getObject(id)

        if group is None:
            group = doc.addObject(
                "App::DocumentObjectGroup",
                id
            )

        obj = doc.addObject(
            "Part::Feature",
            f"{id}_Block"
        )

        obj.Shape = block

        group.addObject(obj)

        doc.recompute()

        return obj

    def draw_parts(self,parts):
        fig, ax = plt.subplots()

        for part in parts:
            # Parse points from Box
            x1 = part.top_left.x
            y1 = part.top_left.y
            x2 = part.bottom_right.x
            y2 = part.bottom_right.y

            # Draw rectangle
            xs = [x1, x2, x2, x1, x1]
            ys = [y1, y1, y2, y2, y1]

            ax.plot(xs, ys)

        ax.set_aspect("equal")
        ax.grid(True)
        plt.show()    


#
# Testing input
#

##
## RAMP OFFSET VALUE IS THE STARTIONG CORNETR OF THE RAMP NOT THE POST
##

deck_test={"Length":"144",
      "Width": "96",
      "height_to_door": "36",
      "pavers_house": True,
      "No_handrail_side": ["Left","Bottom"],
      "decking_orientation": "Length"
      }

Ramp={
        "Description": "8ft,8ft,LAN,8ft",
        "Ramp_connection_side": "Back",
        "Ramp_connection_corner": "Back_Left",
        "Ramp_connection_offset": 20
    }

stairs = {
    "Stair1": {
        "Stair_width": 36,
        "Stair_connection_side": "Front",
        "Stair_connection_corner": "Front_Right",
        "Stair_connection_offset": 15
    },
    "Stair2": {
            "Stair_width": 36,
            "Stair_connection_side": "Back",
            "Stair_connection_corner": "Back_Left",
            "Stair_connection_offset": 0
        },
}
#stairs ={} ##############################

stairs = {
    "Stair_Front_Front_Left": {
        "Stair_width": 36,
        "Stair_connection_side": "Front",
        "Stair_connection_corner": "Front_Left",
        "Stair_connection_offset": 15,
    },
    "Stair_Front_Front_Right": {
        "Stair_width": 36,
        "Stair_connection_side": "Front",
        "Stair_connection_corner": "Front_Right",
        "Stair_connection_offset": 15,
    },
    "Stair_Back_Back_Left": {
        "Stair_width": 36,
        "Stair_connection_side": "Back",
        "Stair_connection_corner": "Back_Left",
        "Stair_connection_offset": 15
    },
    "Stair_Back_Back_Right": {
        "Stair_width": 36,
        "Stair_connection_side": "Back",
        "Stair_connection_corner": "Back_Right",
        "Stair_connection_offset": 15,
    },
    "Stair_Left_Front_Left": {
        "Stair_width": 36,
        "Stair_connection_side": "Left",
        "Stair_connection_corner": "Left_Front",
        "Stair_connection_offset": 15
    },
    "Stair_Left_Back_Left": {
        "Stair_width": 36,
        "Stair_connection_side": "Left",
        "Stair_connection_corner": "Left_Back",
        "Stair_connection_offset": 15,
    },
    "Stair_Right_Front_Right": {
        "Stair_width": 36,
        "Stair_connection_side": "Right",
        "Stair_connection_corner": "Right_Front",
        "Stair_connection_offset": 15
    },
    "Stair_Right_Back_Right": {
        "Stair_width": 36,
        "Stair_connection_side": "Right",
        "Stair_connection_corner": "Right_Back",
        "Stair_connection_offset": 15,
    },
}
deck={"Length":"96",
      "Width": "144",
      "height_to_door": "32",
      "pavers_house": False,
      "No_handrail_side": ["Left"],
      "decking_orientation": "Length"
      }

deck2={"Length":"192",
      "Width": "192",
      "height_to_door": "36",
      "pavers_house":  False,
     "No_handrail_side": ["Front"],
      "decking_orientation": "Width"
      }
deck3={"Length":"96",
      "Width": "96",
      "height_to_door": "13",
      "pavers_house": False,
      "No_handrail_side": ["Left"],
      "decking_orientation": "Length"
      }

deck_test_set=[]
deck_test_set.append(deck_test)

valid_corners = {
    "Back": ["Back_Left", "Back_Right"],
    "Front": ["Front_Left", "Front_Right"],
    "Left": ["Left_Back", "Left_Front"],
    "Right": ["Right_Back", "Right_Front"]
}
"""
for side, corners in valid_corners.items():
    for corner in corners:
        test_ramp = Ramp.copy()
        test_ramp["Ramp_connection_side"] = side
        test_ramp["Ramp_connection_corner"] = corner

        print(f"Testing: {side=} {corner=}")
        Main(deck_test,Ramp)
"""

main=Main(deck2,None,stairs)



timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
file_path = (
    rf"C:\Users\weshu\OneDrive\Desktop\IMPACT 2026"
    rf"\Deck_{timestamp}.FCStd"
)
doc.saveAs(file_path)

"""

subprocess.Popen([
    r"C:\Program Files\FreeCAD 1.1\bin\FreeCAD.exe",
    file_path
])

se=input("Press Enter to exit...")
"""







#& "C:\Users\weshu\AppData\Local\Programs\FreeCAD 1.1\bin\python.exe" Big_boi.py



"""
deck={"Length":"96",
      "Width": "144",
      "decking_orientation": "Width"
      }

main=Main(deck_test)



overall_design = {
    "Deck": {
        "length": 96,
        "width": 96,
        "decking_orientation": "Width"
    },
    "Ramp": {
        "Description": "8ft,8ft,LAN,8ft",
        "Ramp_connection_side": "Left",
        "Ramp_connection_corner": "Back_Left",
        "Ramp_connection_offset": 24
    }
    "Stairs": {
        Stair1: {
        stair_width: 48,
        "Ramp_connection_side": "Front",
        "Ramp_connection_corner": "Front_left",
        "Ramp_connection_offset": 24
        }

    
    }
}
"""




