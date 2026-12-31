from dataclasses import dataclass
from dataclasses import replace
from datetime import datetime
from itertools import combinations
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
class Complex_Box(Box):
    angle_front: float = 0
    angle_back: float = 0
    direction: str = "-y"

@dataclass
class Post(Box):
    ending: str = None  # "block", "paver", or "concrete"

@dataclass
class Complex_post(Post):
    angle_top: float = 0
    direction: str = "-y"

class Stair:
    def __init__(self, width, stair_drop, name="Stair", post_width=3.5, handrail_height=36):
        self.width = width
        self.stair_drop = stair_drop
        self.name = name
        self.post_width = post_width
        self.handrail_height = handrail_height

        self.stair_run = 11.0
        self.stair_rise = 0.0
        self.stair_parts = []
        self.build_stair()

    def build_stair(self):
        max_riser_height = 7.5
        num_risers = math.ceil(self.stair_drop / max_riser_height)
        self.stair_rise = self.stair_drop / num_risers
        num_treads = num_risers - 1
        total_run = num_treads * self.stair_run

        w = self.width
        pw = self.post_width
        tread_thickness = 1.5  # 2x6 / 2x12 tread thickness

        # Treads in local -y space (anchor at (0, 0), deck surface at z = 5.5)
        for i in range(num_treads):
            y_top = -(i * self.stair_run)
            y_bot = y_top - self.stair_run
            tread_z = 5.5 - ((i + 1) * self.stair_rise)

            tread = Box(
                Point(0, y_top),
                Point(w, y_bot),
                tread_thickness,
                tread_z,
                f"{self.name}_Tread",
            )
            self.stair_parts.append(tread)

        # Bottom (front) posts at the end of the stair run
        ground_z = 5.5 - self.stair_drop
        post_top = ground_z + self.handrail_height
        post_height = post_top - (ground_z - 12)  # 12" into ground/concrete

        front_left_post = Complex_post(
            Point(-pw, -total_run + pw),
            Point(0, -total_run),
            post_height,
            post_top,
            f"{self.name}_Post",
            "concrete",
            0,
            "-y",
        )
        front_right_post = Complex_post(
            Point(w, -total_run + pw),
            Point(w + pw, -total_run),
            post_height,
            post_top,
            f"{self.name}_Post",
            "concrete",
            0,
            "-y",
        )
        self.stair_parts.extend([front_left_post, front_right_post])

    def get_parts(self):
        return self.stair_parts

class Frame:
    def __init__(self, anchor,length, direction, angle, angle_number, ramp_width,starting_z,type,ground,name):
        self.anchor = anchor

        self.anchor_x = anchor.x
        self.anchor_y = anchor.y
        self.starting_z = starting_z
        self.type = type
        self.ground = ground
        self.name = name

        self.box_length = length
        self.direction = direction
        self.angle = angle
        self.angle_number = angle_number
        #self.z = z
        self.parts = []

        self.ramp_width = ramp_width
        self.frame_width = 1.5
        self.post_width = 3.5

        self.handrail_height = 36

        self.side_map = {
            "Right": (1, 0),    # +x
            "Left":  (-1, 0),   # -x
            "Back":  (0, 1),    # +y
            "Front": (0, -1),   # -y
        }
        self.make_2x6_frame()

    def _rotate_point_around_anchor(self, pt, direction):
        dx = pt.x - self.anchor.x
        dy = pt.y - self.anchor.y

        # Reference orientation is "-y" (0 deg).
        # Step order matches directions = ["-y", "x", "+y", "-x"].
        if direction == "-y":
            rx, ry = dx, dy
        elif direction in ("x", "+x"):
            # 90° CCW relative to "-y"
            rx, ry = -dy, dx
        elif direction == "+y":
            # 180° flip
            rx, ry = -dx, -dy
        elif direction == "-x":
            # 90° CW relative to "-y"
            rx, ry = dy, -dx
        else:
            raise ValueError(f"Unsupported direction: {direction!r}")

        return Point(self.anchor.x + rx, self.anchor.y + ry)

    def _rotate_box_around_anchor(self, box, direction):
        if direction == "-y":
            return box

        corners = [
            box.top_left,
            box.top_right,
            box.bottom_left,
            box.bottom_right,
        ]
        rotated = [self._rotate_point_around_anchor(pt, direction) for pt in corners]

        xs = [pt.x for pt in rotated]
        ys = [pt.y for pt in rotated]

        top_left = Point(min(xs), max(ys))
        bottom_right = Point(max(xs), min(ys))

        if isinstance(box, Complex_post):
            return Complex_post(
                top_left, bottom_right, box.height, box.z, box.id,
                box.ending, box.angle_top, direction
            )
        if isinstance(box, Complex_Box):
            return Complex_Box(
                top_left, bottom_right, box.height, box.z, box.id,
                box.angle_front, box.angle_back, direction
            )
        return Box(top_left, bottom_right, box.height, box.z, box.id)
    def _make_cleat(self, x_left, x_right, y_top, y_bot, ground_z, ending=None, safe_cleat=4, angle=None, direction="-y"):
        if angle is None:
            angle = self.angle_number

        d = self.anchor.y - y_top
        drop = d * math.tan(math.radians(self.angle_number)) if self.type == "Slope" else 0
        frame_bottom = self.starting_z - drop
        cleatable = frame_bottom - ground_z

        if ending is None:
            if (cleatable - 7) > safe_cleat:
                ending = "block"
            elif (cleatable - 1.5) > safe_cleat:
                ending = "paver"
            else:
                ending = "concrete"

        offset_map = {"block": 8.25, "paver": 1.5, "concrete": 0}
        cleat_height = cleatable - offset_map.get(ending, 0)

        if cleat_height <= 0:
            return None

        return Complex_post(
            Point(x_left, y_top),
            Point(x_right, y_bot),
            cleat_height,
            frame_bottom,
            self.name + "_Cleat",
            None,
            angle,
            direction,
        )
    
    def make_2x6_frame(self):
        ax, ay = self.anchor.x, self.anchor.y
        w = self.ramp_width
        length = self.box_length
        fw = self.frame_width
        parts = []

        # Build corners in local (-y) space first
        if self.direction == "-y":
            self.box_top_left = Point(ax, ay)
            self.box_top_right = Point(ax + w, ay)
            self.box_bottom_left = Point(ax, ay - length)
            self.box_bottom_right = Point(ax + w, ay - length)

        if self.angle == "FA":
            self.angle_front = self.angle_number
            self.angle_back = 0
        elif self.angle == "BA":
            self.angle_front = 0
            self.angle_back = self.angle_number
        elif self.angle == "FABA":
            self.angle_front = self.angle_number
            self.angle_back = self.angle_number
        else:
            self.angle_front = 0
            self.angle_back = 0
        #print("Angle front:", self.angle_front, "Angle back:", self.angle_back, self.angle)
        #input("Press Enter to continue...")
        local_top_45 = Complex_Box(
            Point(ax + fw, ay),
            Point(ax + w - fw, ay - fw),
            5.5, self.starting_z, "ramp_test", 0,0
        )
        sloped = (self.type == "Slope")
        dx_b = 5.5 * math.tan(math.radians(abs(self.angle_back))) if (sloped and self.angle_back) else 0
        self.effective_len = length - dx_b
        self.run = self._run_at_point(self.effective_len) if sloped else length
        end_y = ay - self.run

        if sloped:
            local_bottom_45 = Complex_Box(
                Point(ax + fw, end_y + fw),
                Point(ax + w - fw, end_y),
                5.5, self.starting_z - self._drop_at_point(self.effective_len), self.name, 0, 0
            )
        else:
            local_bottom_45 = Complex_Box(
                            Point(ax + fw, ay - length + fw),
                            Point(ax + w - fw, ay - length),  
                            5.5, self.starting_z, self.name, 0,0
                        )

        # blocking
        if self.box_length <= 48:
            num_of_supports = 2
        elif self.box_length <= 96:
            num_of_supports = 4
        elif self.box_length <= 162:
            num_of_supports = 6
        else:
            num_of_supports = 8

        spacing = self.box_length / (num_of_supports + 1)
        for i in range(num_of_supports):
            dist = (i + 1) * spacing

            if sloped:
                y_center = ay - self._run_at_point(dist)
                block_z = self.starting_z - self._drop_at_point(dist)
            else:
                y_center = ay - dist
                block_z = self.starting_z

            if i % 2 == 0:
                # Left bay (left rail to mid joist)
                x_left = ax + fw
                x_right = ax + w / 2 - fw / 2
            else:
                # Right bay (mid joist to right rail)
                x_left = ax + w / 2 + fw / 2
                x_right = ax + w - fw

            blocking = Complex_Box(
                Point(x_left, y_center + fw / 2),
                Point(x_right, y_center - fw / 2),
                5.5,
                block_z,
                self.name + "_Blocking",
                0,
                0,
            )
            parts.append(blocking)
            

        # complex boxes
        local_8ft_L = Complex_Box(
            Point(ax, ay),
            Point(ax + fw, ay - length),
            5.5, self.starting_z, self.name, self.angle_front, self.angle_back
        )
        local_8ft_R = Complex_Box(
            Point(ax + w - fw, ay),
            Point(ax + w, ay - length),
            5.5, self.starting_z, self.name, self.angle_front, self.angle_back
        )
        local_mid_joist = Complex_Box(
            Point(ax + w/2-fw/2, ay-fw),
            Point(ax + w/2+fw/2, ay - length+(fw)),
            5.5, self.starting_z, self.name, self.angle_front, self.angle_back
        )

        # POSTS
        prefix = self.name.split("_", 1)[0]

        back_post_flush = (self.angle_back != 0 or prefix in ["UTURNL","UTURNR"])

        if back_post_flush:
            near_y = end_y + self.post_width
        else:
            near_y = end_y + self.post_width / 2
        far_y = near_y - self.post_width

        #print(self.name,back_post_flush)

        d = ay - near_y   # horizontal distance to the uphill face of the post
        drop = d * math.tan(math.radians(self.angle_number)) if sloped else 0
        post_angle = self.angle_number if sloped else 0

        ground_z = 5.5 + 1 - self.ground
        frame_bottom = self.starting_z - drop
        post_top = frame_bottom + 5.5 + self.handrail_height
        cleatable = frame_bottom - ground_z
        safe_cleat = 4

        if cleatable - 5.5 >= safe_cleat:
            ending, seat = "block", 5.5
        elif cleatable - 1.5 >= safe_cleat:
            ending, seat = "paver", 1.5
        else:
            ending, seat = "concrete", -12

        post_height = post_top - (ground_z + seat)
        if ending == "concrete":
            post_height = post_top - (frame_bottom - 12)

        
        if prefix not in ["TL","TR","UTURNL","UTURNR","LAN"]:
            # stop funf
            back_left_post = Complex_post(Point(ax-self.post_width, near_y), Point(ax, far_y), post_height, post_top, self.name+"_Post", ending, post_angle)
            back_right_post = Complex_post(Point(ax+w, near_y), Point(ax+w+self.post_width, far_y), post_height, post_top, self.name+"_Post", ending, post_angle)

            if self.box_length > 96:
                # middle support posts (centered at halfway along the run)
                beam_height = 5.5
                mid_y = ay - self.run / 2
                mid_near_y = mid_y + self.post_width / 2
                mid_far_y = mid_y - self.post_width / 2

                mid_d = ay - mid_near_y
                mid_drop = mid_d * math.tan(math.radians(self.angle_number)) if sloped else 0
                mid_frame_bottom = self.starting_z - mid_drop
                mid_beam_bottom = mid_frame_bottom - beam_height
                mid_post_top = mid_frame_bottom + 5.5 + self.handrail_height

                # Cleatable distance is measured from the bottom of the 2x6 beam to the ground
                mid_cleatable = mid_beam_bottom - ground_z

                if mid_cleatable - 5.5 >= safe_cleat:
                    mid_ending, mid_seat = "block", 5.5
                elif mid_cleatable - 1.5 >= safe_cleat:
                    mid_ending, mid_seat = "paver", 1.5
                else:
                    mid_ending, mid_seat = "concrete", -12

                mid_post_height = (
                    mid_post_top - (mid_beam_bottom - 12)
                    if mid_ending == "concrete"
                    else mid_post_top - (ground_z + mid_seat)
                )

                middle_left_post = Complex_post(
                    Point(ax - self.post_width, mid_near_y),
                    Point(ax, mid_far_y),
                    mid_post_height, mid_post_top, self.name + "_Post", mid_ending, post_angle
                )
                middle_right_post = Complex_post(
                    Point(ax + w, mid_near_y),
                    Point(ax + w + self.post_width, mid_far_y),
                    mid_post_height, mid_post_top, self.name + "_Post", mid_ending, post_angle
                )

                # 2x6 beam bolted to the uphill face of both 4x4s, directly under the frame
                middle_beam = Complex_Box(
                    Point(ax - self.post_width, mid_near_y + fw),
                    Point(ax + w + self.post_width, mid_near_y),
                    beam_height, mid_beam_bottom, self.name + "_Beam", 0, 0
                )

                parts.extend([middle_left_post, middle_right_post, middle_beam])


        else:
            if prefix == "TL":
                back_left_post = Complex_post(Point(ax+self.frame_width, end_y), Point(ax+self.post_width+self.frame_width, end_y-self.post_width), post_height, post_top, self.name+"_Post", ending, 0)
                back_right_post = Complex_post(Point(ax+w, end_y), Point(ax+w+self.post_width, end_y-self.post_width), post_height, post_top, self.name+"_Post", ending, self.angle_number )
            elif prefix == "TR":
                back_left_post = Complex_post(Point(ax - self.post_width, end_y), Point(ax, end_y - self.post_width), post_height, post_top, self.name + "_Post", ending, self.angle_number)
                back_right_post = Complex_post(Point(ax + w - self.frame_width - self.post_width, end_y), Point(ax + w - self.frame_width, end_y - self.post_width), post_height, post_top, self.name + "_Post", ending, 0)
            
            elif prefix == "UTURNL":
                back_left_post = Complex_post(Point(ax - self.post_width, near_y), Point(ax, far_y), post_height, post_top, self.name + "_Post", ending, post_angle)
                back_right_post = Complex_post(Point(ax + w, near_y), Point(ax + w + self.post_width, far_y), post_height, post_top, self.name + "_Post", ending, post_angle)
                front_left_post = Complex_post(Point(ax - self.post_width, ay), Point(ax, ay - self.post_width), post_height, post_top, self.name + "_Post", ending, post_angle)
                parts.extend([front_left_post])

            elif prefix == "UTURNR":
                back_left_post = Complex_post(Point(ax - self.post_width, near_y), Point(ax, far_y), post_height, post_top, self.name + "_Post", ending, post_angle)
                back_right_post = Complex_post(Point(ax + w, near_y), Point(ax + w + self.post_width, far_y), post_height, post_top, self.name + "_Post", ending, post_angle)
                front_right_post = Complex_post(Point(ax + w, ay), Point(ax + w + self.post_width, ay - self.post_width), post_height, post_top, self.name + "_Post", ending, post_angle)
                parts.extend([front_right_post])
            elif prefix == "LAN":
                back_left_post = Complex_post(Point(ax - self.post_width, end_y), Point(ax, end_y - self.post_width), post_height, post_top, self.name + "_Post", ending, post_angle)
                back_right_post = Complex_post(Point(ax + w, end_y), Point(ax + w + self.post_width, end_y - self.post_width), post_height, post_top, self.name + "_Post", ending, post_angle)
                
                
        
        
        parts.extend([back_left_post, back_right_post])
        

        parts.extend([local_top_45, local_8ft_L, local_8ft_R, local_bottom_45, local_mid_joist])

        # cleats
        if (self.anchor == Point(0,0)):
            # what is the ramp post endings 

            two4=3.5
            d = ay - near_y   # horizontal distance to the uphill face of the post
            drop = 0
            post_angle = self.angle_number if sloped else 0
    
            ground_z = 5.5 + 1 - self.ground
            frame_bottom = self.starting_z - drop
            post_top = frame_bottom + 5.5 + self.handrail_height
            cleatable = frame_bottom - ground_z

            if ((cleatable-7) > safe_cleat):
                # ending posts is a block
                ending="block"
                offset_ft=8.25
    
            elif ((cleatable-1.5) > safe_cleat):
                # ending is a paver
                ending="paver"
                offset_ft=1.5
            else:
                # ending is concrete
                ending="concrete"
                offset_ft=0

            left_top_cleat = Complex_post(Point(ax, ay), Point(ax+fw, ay - two4), cleatable-offset_ft, frame_bottom, self.name+"_Cleat", None, post_angle)
            right_top_cleat = Complex_post(Point(ax + w-fw, ay), Point(ax+w, ay - two4), cleatable-offset_ft, frame_bottom, self.name+"_Cleat", None, post_angle)

            parts.extend([left_top_cleat, right_top_cleat])
        
        # cleats (sloped sections only)
        if sloped:
            two4 = 3.5
            cleats = []

            # Front cleats at the deck connection (no front posts on first box)
            if self.anchor == Point(0, 0):
                cleats.append(self._make_cleat(ax, ax + fw, ay, ay - two4, ground_z, safe_cleat=safe_cleat))
                cleats.append(self._make_cleat(ax + w - fw, ax + w, ay, ay - two4, ground_z, safe_cleat=safe_cleat))

            # Add a cleat under the rim joist for every post on this sloped frame
            for part in parts:
                if isinstance(part, Complex_post) and not (part.id and part.id.endswith("_Cleat")):
                    if part.center.x < ax + w / 2:
                        x_left, x_right = ax, ax + fw
                    else:
                        x_left, x_right = ax + w - fw, ax + w

                    cleats.append(
                        self._make_cleat(
                            x_left, x_right,
                            part.top_left.y, part.bottom_right.y,
                            ground_z,
                            ending=part.ending,
                            safe_cleat=safe_cleat,
                        )
                    )

            parts.extend([c for c in cleats if c is not None])

        elif prefix in ("TL", "TR","LAN"):
            two6 = 5.5
            two4 = 3.5
            cleats = []

            if prefix == "TL":
                # 1. Outer-front post: flat 2x6 under left rail
                cleats.append(self._make_cleat(
                    ax-two6+fw, ax+fw, ay, ay-fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                # 2. Outer-back post: flat 2x6 under back rim joist
                cleats.append(self._make_cleat(
                    ax, ax + two6, end_y + fw, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                # 3. Inner-back post: flat 2x6 under right rail + sloped 2x4 for outgoing (+x) ramp
                cleats.append(self._make_cleat(
                    ax + w - fw, ax + w, end_y - two6+fw, end_y+fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                cleats.append(self._make_cleat(
                    ax + w, ax + w + two4, end_y + fw, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction="x"
                ))
                # 4. Inner-front post: sloped 2x4 for outgoing (+x) ramp
                cleats.append(self._make_cleat(
                    ax + w, ax + w + two4, ay, ay - fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction="x"
                ))

            elif prefix == "TR":
                # 1. Outer-front post: flat 2x6 under right rail
                cleats.append(self._make_cleat(
                    ax + w - fw, ax + w + two6 - fw, ay, ay - fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                # 2. Outer-back post: flat 2x6 under back rim joist
                cleats.append(self._make_cleat(
                    ax + w - two6, ax + w, end_y + fw, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                # 3. Inner-back post: flat 2x6 under left rail + sloped 2x4 for outgoing (-x) ramp
                cleats.append(self._make_cleat(
                    ax, ax + fw, end_y - two6 + fw, end_y + fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ))
                cleats.append(self._make_cleat(
                    ax - two4, ax, end_y + fw, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction="-x"
                ))
                # 4. Inner-front post: sloped 2x4 for outgoing (-x) ramp
                cleats.append(self._make_cleat(
                    ax - two4, ax, ay, ay - fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction="-x"
                ))

            elif prefix == "LAN":
                two6 = 5.5
                two4 = 3.5
                pw = self.post_width
                cleats = [
                    # Front flat 2x6 cleats (flush with outer face of posts)
                    self._make_cleat(
                        ax - pw, ax - pw + two6, ay, ay - fw,
                        ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                    ),
                    self._make_cleat(
                        ax + w + pw - two6, ax + w + pw, ay, ay - fw,
                        ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                    ),
                    # Back flat 2x6 cleats (flush with outer face of posts)
                    self._make_cleat(
                        ax - pw, ax - pw + two6, end_y + fw, end_y,
                        ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                    ),
                    self._make_cleat(
                        ax + w + pw - two6, ax + w + pw, end_y + fw, end_y,
                        ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                    ),
                    # Back angled 2x4 cleats for the outgoing sloped ramp (left & right)
                    self._make_cleat(
                        ax, ax + fw, end_y, end_y - two4,
                        ground_z, ending=ending, safe_cleat=safe_cleat,
                        angle=self.angle_number, direction="-y"
                    ),
                    self._make_cleat(
                        ax + w - fw, ax + w, end_y, end_y - two4,
                        ground_z, ending=ending, safe_cleat=safe_cleat,
                        angle=self.angle_number, direction="-y"
                    ),
                ]
        elif prefix in ("UTURNL", "UTURNR"):
            two6 = 5.5
            two4 = 3.5
            pw = self.post_width
            mid_y = ay - length / 2

            cleats = [
                # 4 corner flat 2x4 cleats (under left & right rails at front and back)
                self._make_cleat(
                    ax, ax + fw, ay, ay - two4,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ),
                self._make_cleat(
                    ax + w - fw, ax + w, ay, ay - two4,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ),
                self._make_cleat(
                    ax, ax + fw, end_y + two4, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ),
                self._make_cleat(
                    ax + w - fw, ax + w, end_y + two4, end_y,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                ),
            ]

            if prefix == "UTURNL":
                cx_left, cx_right = ax + w - fw, ax + w
                ex_left, ex_right, ex_dir = ax + w, ax + w + two4, "x"
            else:  # UTURNR
                cx_left, cx_right = ax, ax + fw
                ex_left, ex_right, ex_dir = ax - two4, ax, "-x"

            # Center shared post flat 2x6 cleat
            cleats.append(
                self._make_cleat(
                    cx_left, cx_right, mid_y + two6 / 2, mid_y - two6 / 2,
                    ground_z, ending=ending, safe_cleat=safe_cleat, angle=0
                )
            )

            # 2 sloped 2x4 exit cleats (center post side & far outer post side)
            cleats.append(
                self._make_cleat(
                    ex_left, ex_right, mid_y - pw / 2, mid_y - pw / 2 - fw,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction=ex_dir
                )
            )
            cleats.append(
                self._make_cleat(
                    ex_left, ex_right, end_y + pw + fw, end_y + pw,
                    ground_z, ending=ending, safe_cleat=safe_cleat,
                    angle=self.angle_number, direction=ex_dir
                )
            )

            
            
            
            

        parts.extend([c for c in cleats if c is not None])



        # Rotate each box around self.anchor for the other 3 directions
        if self.direction != "-y":
            parts = [self._rotate_box_around_anchor(box, self.direction) for box in parts]

        self.parts.extend(parts)

    def _drop_at_point(self, distance):
        return distance * math.sin(math.radians(self.angle_number))

    def _run_at_point(self, distance):
        return distance * math.cos(math.radians(self.angle_number))
    def get_run(self):
        return self.run
    
    def get_parts(self):
        return self.parts
    
    def get_length(self):
        return self.box_length

    def get_width(self):
        return self.ramp_width

    def get_drop(self):
        if (self.type == "Slope"):
            return self._drop_at_point(self.box_length)
        else:
            return 0



        

    

    
#print(obj.top_left.x)  # 0
#print(deck.top_right.y)    # 96

class Main:
    # a ramp is a ramp without a deck, think about that
    def __init__(self,deck=None,ramp=None,stairs=None):
        self.deck_config=deck
        self.ramp_config=ramp
        self.stairs_config_list=stairs
        self.design_mat_list = {}
        if (ramp != None):
            self.deck_ramp=True
            self.ramp_description= ramp["Description"]
            self.ramp_slope= ramp["Slope"]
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

        self.ramp_width=51.5

        self.max_span=96

        # holders
        self.frame=[]
        self.joist=[]
        self.extra_post=[]
        self.posts=[]
        self.beam_boxes=[]
        self.cleats=[]
        self.final_posts=[]
        self.deck_final=[]
        self.rails=[]

        # ramp holder
        self.ramp_final=[]

        # Mat total
        self.total_cleat_dist=0


        if self.deck_config != None:
            self.design_deck(self.deck_config,self.ramp_config,self.stairs_config_list)
        
    

    def design_mat_list_add(self, box):
        def _near(value: float, target: float, tol: float = 1e-2) -> bool:
            return math.isclose(value, target, abs_tol=tol)

        box_length = abs(box.bottom_right.x - box.top_left.x)
        box_width = abs(box.bottom_right.y - box.top_left.y)
        box_height = box.height

        # Cross-section = two smallest dimensions; cut_length = longest dimension
        axes = sorted([box_length, box_width, box_height])
        w, h, cut_length = axes[0], axes[1], axes[2]

        lumber_type = "unknown"
        if _near(w, 1.5):
            if _near(h, 3.5):
                lumber_type = "2x4"
            elif _near(h, 5.5):
                lumber_type = "2x6"
            elif _near(h, 7.5):
                lumber_type = "2x8"
            elif _near(h, 9.5):
                lumber_type = "2x10"
            elif _near(h, 11.5):
                lumber_type = "2x12"
        elif _near(w, 3.5) and _near(h, 3.5):
            lumber_type = "4x4"
        elif _near(w, 0.75) and _near(h, 5.5):
            lumber_type = "1x6"
        else:
            print(
                f"Unknown dimensions: x={box_length}, y={box_width}, z={box_height}"
            )

        print("Lumber type:", lumber_type, cut_length, w, h)

        def board_finder(lumber_type, cut_length):
            if lumber_type == "2x4":
                if cut_length <= 96:
                    return "2x4x8"
                if cut_length <= 120:
                    return "2x4x10"
                if cut_length <= 144:
                    return "2x4x12"
                if cut_length <= 192:
                    return "2x4x16"
                else:
                    return "Major Error, or board to long..."
            if lumber_type == "2x6":
                if cut_length <= 96:
                    return "2x6x8"
                if cut_length <= 120:
                    return "2x6x10"
                if cut_length <= 144:
                    return "2x6x12"
                if cut_length <= 192:
                    return "2x6x16"
                else:
                    return "Major Error, or board to long..."
            if lumber_type == "2x8":
                if cut_length <= 96:
                    return "2x8x8"
                if cut_length <= 120:
                    return "2x8x10"
                if cut_length <= 144:
                    return "2x8x12"
                if cut_length <= 192:
                    return "2x8x16"
                else:
                    return "Major Error, or board to long..."
            if lumber_type == "2x10":
                if cut_length <= 96:
                    return "2x10x8"
                if cut_length <= 120:
                    return "2x10x10"
                if cut_length <= 144:
                    return "2x10x12"
                if cut_length <= 192:
                    return "2x10x16"
                else:
                    return "Major Error, or board to long..."
            if lumber_type == "2x12":
                if cut_length <= 96:
                    return "2x12x8"
                if cut_length <= 120:
                    return "2x12x10"
                if cut_length <= 144:
                    return "2x12x12"
                if cut_length <= 192:
                    return "2x12x16"
                else:
                    return "Major Error, or board to long..."
            if lumber_type == "4x4":
                if cut_length <= 96:
                    return "4x4x8"
                if cut_length <= 120:
                    return "4x4x10"
                if cut_length <= 144:
                    return "4x4x12"
                if cut_length <= 192:
                    return "4x4x16"
                else:
                    return "Major Error, or board to long..."

        cat="unknown"
        
        if box in self.frame:
            cat="frame"
        elif box in self.joist:
            cat="joist"
        elif box in self.extra_post:
            cat="extra_post"
        elif box in self.posts:
            cat="post"
        elif box in self.beam_boxes:
            cat="beam"
        elif box in self.cleats:
            cat="cleat"
        print("Category:", cat)

        picked_board=None
        if cat != "cleat":
            picked_board=board_finder(lumber_type, cut_length)
        else:
            self.total_cleat_dist += cut_length

        if picked_board is not None:
            if cat not in self.design_mat_list:
                self.design_mat_list[cat] = []

            found = False
            for entry in self.design_mat_list[cat]:
                if entry[0] == picked_board:
                    entry[1] += 1
                    found = True
                    break

            if not found:
                self.design_mat_list[cat].append([picked_board, 1])

        for section, board_list in self.design_mat_list.items():
            for board, count in board_list:
                print(f"Section: {section}, Board: {board}, Count: {count}")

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

        self.frame=[left_frame,right_frame,back_frame,front_frame]

        #self.frame=[] #########################################################################################################################
        
        #
        # joists
        #
        self.joist = []
        if self.deck_decking_orientation == "Width":
            interior_width = self.deck_width - (2 * self.frame_lumber_width)
            num_spaces = math.ceil(interior_width / self.max_joist_spacing)
            spacing = interior_width / num_spaces
            for i in range(1, num_spaces):
                x = self.frame_lumber_width + (i * spacing)
                self.joist.append(Box(Point(x - self.frame_lumber_width/2, -self.frame_lumber_width),Point(x + self.frame_lumber_width/2,-self.deck_length+self.frame_lumber_width),self.frame_lumber_height,0,"Joist"))
        else:
            interior_length = self.deck_length - (2 * self.frame_lumber_width)
            num_spaces = math.ceil(
                interior_length / self.max_joist_spacing
            )
            spacing = interior_length / num_spaces
            for i in range(1, num_spaces):
                y = -(self.frame_lumber_width +(i * spacing))
                self.joist.append(Box(Point(self.frame_lumber_width, y - self.frame_lumber_width/2),Point(self.deck_width-self.frame_lumber_width,y + self.frame_lumber_width/2),self.frame_lumber_height,0,"Joist"))

        #self.joist = [] #########################################################################################################################

        #
        #  Post
        #

        # 4 corners
        #self.deck_height_to_door + self.post_height_above_frame - self.pavers_house
        #  self.deckblock_height
        self.cleatable_dist = self.deck_height_to_door - self.frame_lumber_height - self.decking_lumber_height

        max_post_height = self.post_height_above_frame + self.deck_height_to_door - self.frame_lumber_height - self.decking_lumber_height

        if (self.pavers_house == True):
            if ((self.cleatable_dist-self.paver_height) > self.min_cleat_length):
                # ending is a paver
                ending="paver"
                post_height=max_post_height-self.paver_height
            else:
                # ending is concrete
                ending="concrete"
                post_height=self.post_height_above_frame+self.concrete_depth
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
            post_height=self.post_height_above_frame+self.concrete_depth

        bottom_left_post=Post(Point(self.frame_lumber_width, -self.deck_length+self.frame_lumber_width),Point(self.post_width+self.frame_lumber_width, -self.deck_length+self.frame_lumber_width+self.post_width),post_height,self.post_height_above_frame,"Post",ending)
        bottom_right_post=Post(Point(self.deck_width-self.frame_lumber_width-self.post_width, -self.deck_length+self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.deck_length+self.frame_lumber_width+self.post_width),post_height,self.post_height_above_frame,"Post",ending)
        if (self.pavers_house == False):
            top_left_post=Post(Point(self.frame_lumber_width, -self.frame_lumber_width),Point(self.post_width+self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            top_right_post=Post(Point(self.deck_width-self.frame_lumber_width-self.post_width, -self.frame_lumber_width),Point(self.deck_width-self.frame_lumber_width, -self.frame_lumber_width-self.post_width),post_height,self.post_height_above_frame,"Post",ending)
            
        # If Ramp
        self.extra_post=[]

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

                    self.extra_post.append(ramp_post1)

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

                    self.extra_post.extend((ramp_post1, ramp_post2))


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

                    self.extra_post.append(ramp_post1)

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

                    self.extra_post.extend((ramp_post1, ramp_post2))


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

                    self.extra_post.append(ramp_post1)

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

                    self.extra_post.extend((ramp_post1, ramp_post2))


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

                    self.extra_post.append(ramp_post1)

                else:
                    if self.ramp_connection_corner == "Right_Back":
                        # Offset is measured from the back edge toward the front.
                        first_y = -self.ramp_connection_offset + self.post_width
                        second_y = first_y - self.ramp_width

                        ramp_post1 = Post(
                            Point(right_x, first_y),
                            Point(right_outer_x, first_y + self.post_width),
                            post_height,
                            self.post_height_above_frame,
                            "Ramp_post1",
                            ending,
                        )
                        ramp_post2 = Post(
                            Point(right_x, second_y),
                            Point(right_outer_x, second_y + self.post_width),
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

                    self.extra_post.extend((ramp_post1, ramp_post2))

            else:
                print("Error: Ramp connection side not recognized")

        


        self.posts=[top_left_post,top_right_post,bottom_left_post,bottom_right_post]
        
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

            self.extra_post.extend(stair_posts)


        # 12 or 16ft supports or BEAM
        beam_support_pairs = []


        self.posts.extend(self.extra_post)

        even_more_extra_posts = []

        left_posts=[]
        right_posts=[]
        back_posts=[]
        front_posts=[]
        for post in self.posts:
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
                    self.beam_boxes.append(left_beam)
                    self.beam_boxes.append(right_beam)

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

                    self.beam_boxes.append(left_beam)
                    self.beam_boxes.append(right_beam)
                                         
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
                    self.beam_boxes.append(top_beam)
                    self.beam_boxes.append(bottom_beam)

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
                    self.beam_boxes.append(top_beam)
                    self.beam_boxes.append(bottom_beam)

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
        
        # posts audit, check heights -> where do hand rails need to be in what way

        print("\n"* 10)
        self.posts.extend(even_more_extra_posts)

        for post in self.posts:
            print(post)
        print("\n"* 10)
        left_posts=[]
        right_posts=[]
        back_posts=[]
        front_posts=[]
        for post in self.posts:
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
                self.cleats.append(cleat)
        
        for post in back_posts:
            # front_frame
            cleat_dist = post.height - self.post_height_above_frame
            cleat_height = -self.frame_lumber_height - self.decking_lumber_height  # decking

            top_x = post.bottom_left.x
            bottom_x = post.bottom_right.x
            #print("aiiiiiiiiiiiiiiiiiiiii"+str(post.bottom_left.y - front_frame.bottom_left.y))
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
                self.cleats.append(cleat)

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
                self.cleats.append(cleat)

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
                self.cleats.append(cleat)
                
                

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
                        post.height - self.post_height_above_frame + self.frame_lumber_height,
                        5.5,
                        "post_short",
                        post.ending,
                    )
            elif side == "Back":
                back_hand_rails = []
                for i, post in enumerate(back_posts):
                    back_posts[i] = Post(
                        Point(post.top_left.x, post.top_left.y),
                        Point(post.bottom_right.x, post.bottom_right.y),
                        post.height - self.post_height_above_frame + self.frame_lumber_height,
                        5.5,
                        "post_short",
                        post.ending,
                    )
            elif side == "Left":
                left_hand_rails = []
                for i, post in enumerate(left_posts):
                    left_posts[i] = Post(
                        Point(post.top_left.x, post.top_left.y),
                        Point(post.bottom_right.x, post.bottom_right.y),
                        post.height - self.post_height_above_frame + self.frame_lumber_height,
                        5.5,
                        "post_short",
                        post.ending,
                    )
            elif side == "Right":
                right_hand_rails = []
                for i, post in enumerate(right_posts):
                    right_posts[i] = Post(
                        Point(post.top_left.x, post.top_left.y),
                        Point(post.bottom_right.x, post.bottom_right.y),
                        post.height - self.post_height_above_frame + self.frame_lumber_height,
                        5.5,
                        "post_short",
                        post.ending,
                    )

        # final hand rails audit
        #
        """
        frame.extend(back_hand_rails)
                frame.extend(front_hand_rails)
                frame.extend(left_hand_rails)
                frame.extend(right_hand_rails)
                """
        #
        
        
        
        
        front_left_corner=None
        front_right_corner=None
        back_left_corner=None
        back_right_corner=None
        """
        if front_hand_rails != []:
            None
            if left_hand_rails != []:
                # check if front hand rail is to the left of left hand rail
                if front_hand_rails[0].bottom_right.x < left_hand_rails[0].top_left.x:
                    front_left_corner="45connect"
                else:
                    front_left_corner="Straight_Front"
            else:
                front_left_corner="Straight_Front"

            if right_hand_rails != []:
                front_right_corner="45connect"
            else:
                front_right_corner="Straight_Front"

        else:
            front_left_corner="Straight_Left"
            front_right_corner="Straight_Right"
        """
        

        def rail_bounds_2d(rail):
            return (
                min(rail.top_left.x, rail.bottom_right.x),
                max(rail.top_left.x, rail.bottom_right.x),
                min(rail.top_left.y, rail.bottom_right.y),
                max(rail.top_left.y, rail.bottom_right.y),
            )

        def boxes_overlap_2d(a, b, eps=0.0):
            ax1, ax2, ay1, ay2 = rail_bounds_2d(a)
            bx1, bx2, by1, by2 = rail_bounds_2d(b)
            return (
                ax1 < bx2 - eps and ax2 > bx1 + eps
                and ay1 < by2 - eps and ay2 > by1 + eps
            )

        def pair_overlapping_rails_2d(side_rails, *, mode="all", eps=0.0):
            """
            mode:
              - "all": every overlapping (rail_a, rail_b) pair across all rails
              - "same_axis": only pairs from the same side (e.g. front + front)
              - "two_side": only pairs from different sides (e.g. front + left)
            """
            tagged = [
                (side, rail)
                for side, rails in side_rails.items()
                for rail in rails
            ]

            pairs = []
            for (side_a, rail_a), (side_b, rail_b) in combinations(tagged, 2):
                if mode == "same_axis" and side_a != side_b:
                    continue
                if mode == "two_side" and side_a == side_b:
                    continue
                if boxes_overlap_2d(rail_a, rail_b, eps=eps):
                    pairs.append({
                        "sides": (side_a, side_b),
                        "rails": (rail_a, rail_b),
                    })
            return pairs

        def _merge_box_pair(box_a, box_b):
            min_x = min(box_a.top_left.x, box_a.bottom_right.x, box_b.top_left.x, box_b.bottom_right.x)
            max_x = max(box_a.top_left.x, box_a.bottom_right.x, box_b.top_left.x, box_b.bottom_right.x)
            max_y = max(box_a.top_left.y, box_a.bottom_right.y, box_b.top_left.y, box_b.bottom_right.y)
            min_y = min(box_a.top_left.y, box_a.bottom_right.y, box_b.top_left.y, box_b.bottom_right.y)
            return Box(
                top_left=Point(x=min_x, y=max_y),
                bottom_right=Point(x=max_x, y=min_y),
                height=max(box_a.height, box_b.height),
                z=min(box_a.z, box_b.z),
                id=box_a.id or box_b.id,
            )

        def _box_length_for_side(box, side):
            if side in ("front", "back"):
                return abs(box.bottom_right.x - box.top_left.x)
            if side in ("left", "right"):
                return abs(box.bottom_right.y - box.top_left.y)
            raise ValueError(f"Unknown side: {side}")

        def _butt_shorter_to_longer(side_a, box_a, side_b, box_b):
            len_a = _box_length_for_side(box_a, side_a)
            len_b = _box_length_for_side(box_b, side_b)

            if len_a >= len_b:
                longer_side, longer_box = side_a, box_a
                shorter_side, shorter_box = side_b, box_b
            else:
                longer_side, longer_box = side_b, box_b
                shorter_side, shorter_box = side_a, box_a

            l_x1, l_x2 = (
                min(longer_box.top_left.x, longer_box.bottom_right.x),
                max(longer_box.top_left.x, longer_box.bottom_right.x),
            )
            l_y1, l_y2 = (
                min(longer_box.top_left.y, longer_box.bottom_right.y),
                max(longer_box.top_left.y, longer_box.bottom_right.y),
            )

            s_x1, s_x2 = (
                min(shorter_box.top_left.x, shorter_box.bottom_right.x),
                max(shorter_box.top_left.x, shorter_box.bottom_right.x),
            )
            s_top_y = max(shorter_box.top_left.y, shorter_box.bottom_right.y)
            s_bot_y = min(shorter_box.top_left.y, shorter_box.bottom_right.y)

            if shorter_side in ("front", "back"):
                # Check which end of the horizontal rail enters the vertical rail's X span
                overlap_left = max(0.0, min(s_x2, l_x2) - max(s_x1, l_x1))
                if overlap_left <= 0:
                    trimmed_shorter = shorter_box
                elif abs(s_x1 - l_x1) < abs(s_x2 - l_x2):
                    # Left end is inside the corner -> push start to l_x2 (or l_x1 for flush miter)
                    new_x1 = min(l_x2, s_x2)
                    trimmed_shorter = Box(
                        top_left=Point(new_x1, s_top_y),
                        bottom_right=Point(s_x2, s_bot_y),
                        height=shorter_box.height,
                        z=shorter_box.z,
                        id=shorter_box.id,
                    )
                else:
                    # Right end is inside the corner -> pull end back to l_x1
                    new_x2 = max(l_x1, s_x1)
                    trimmed_shorter = Box(
                        top_left=Point(s_x1, s_top_y),
                        bottom_right=Point(new_x2, s_bot_y),
                        height=shorter_box.height,
                        z=shorter_box.z,
                        id=shorter_box.id,
                    )
            else:
                # Vertical rail (left/right): clamp the Y end that enters the horizontal rail's Y span
                dist_top_to_band = abs(s_top_y - (l_y1 + l_y2) / 2)
                dist_bot_to_band = abs(s_bot_y - (l_y1 + l_y2) / 2)
                if dist_top_to_band < dist_bot_to_band:
                    # Top end (closer to 0) is inside the corner -> move top_y down to l_y1
                    new_top_y = min(s_top_y, l_y1)
                    trimmed_shorter = Box(
                        top_left=Point(s_x1, new_top_y),
                        bottom_right=Point(s_x2, s_bot_y),
                        height=shorter_box.height,
                        z=shorter_box.z,
                        id=shorter_box.id,
                    )
                else:
                    # Bottom end (more negative) is inside the corner -> move bot_y up to l_y2
                    new_bot_y = max(s_bot_y, l_y2)
                    trimmed_shorter = Box(
                        top_left=Point(s_x1, s_top_y),
                        bottom_right=Point(s_x2, new_bot_y),
                        height=shorter_box.height,
                        z=shorter_box.z,
                        id=shorter_box.id,
                    )

            if longer_side == side_a:
                return longer_box, trimmed_shorter, longer_side
            return trimmed_shorter, longer_box, longer_side

        side_rails = {
            "front": list(front_hand_rails),
            "back":  list(back_hand_rails),
            "left":  list(left_hand_rails),
            "right": list(right_hand_rails),
        }
        same_axis_pairs = pair_overlapping_rails_2d(side_rails, mode="same_axis")

        # 1. Merge same-axis overlaps (preserving non-overlapping rails and chaining 3+ overlaps)
        final_rails_by_side = {side: list(rails) for side, rails in side_rails.items()}
        for side, rails in final_rails_by_side.items():
            changed = True
            while changed:
                changed = False
                n = len(rails)
                for i in range(n):
                    for j in range(i + 1, n):
                        if boxes_overlap_2d(rails[i], rails[j]):
                            rails[i] = _merge_box_pair(rails[i], rails[j])
                            del rails[j]
                            changed = True
                            break
                    if changed:
                        break

        # 2. Detect two-side overlaps on the merged rails, butt shorter to longer, mark 45connect
        two_side_pairs = pair_overlapping_rails_2d(final_rails_by_side, mode="two_side")

        corner_by_sides = {
            frozenset(("front", "left")): "front_left",
            frozenset(("front", "right")): "front_right",
            frozenset(("back", "left")): "back_left",
            frozenset(("back", "right")): "back_right",
        }
        corner_connections = {}
        adjusted_two_side_pairs = []

        for pair in two_side_pairs:
            side_a, side_b = pair["sides"]
            box_a, box_b = pair["rails"]

            new_a, new_b, longer_side = _butt_shorter_to_longer(side_a, box_a, side_b, box_b)
            adjusted_two_side_pairs.append({
                "sides": (side_a, side_b),
                "orig_rails": (box_a, box_b),
                "rails": (new_a, new_b),
                "longer_side": longer_side,
            })

            corner_name = corner_by_sides.get(frozenset((side_a, side_b)))
            if corner_name:
                corner_connections[corner_name] = "45connect"

        # 3. Write trimmed shorter boxes back into final_rails_by_side (chaining if needed)
        for pair in adjusted_two_side_pairs:
            side_a, side_b = pair["sides"]
            orig_a, orig_b = pair["orig_rails"]
            new_a, new_b = pair["rails"]

            for side, orig_box, new_box in ((side_a, orig_a, new_a), (side_b, orig_b, new_b)):
                if new_box is orig_box:
                    continue
                rails = final_rails_by_side[side]
                for idx, existing in enumerate(rails):
                    if existing is orig_box:
                        rails[idx] = new_box
                        break

        # 4. Determine connected directions for all non-overlapping corners
        zone = self.handrail_board_width * 4
        corner_boxes = {
            "front_left":  (0.0, zone, -zone, 0.0),
            "front_right": (self.deck_width - zone, self.deck_width, -zone, 0.0),
            "back_left":   (0.0, zone, -self.deck_length, -self.deck_length + zone),
            "back_right":  (self.deck_width - zone, self.deck_width, -self.deck_length, -self.deck_length + zone),
        }
        corner_directions = {
            "front_left":  ("front", "left",  "Straight_Front", "Straight_Left"),
            "front_right": ("front", "right", "Straight_Front", "Straight_Right"),
            "back_left":   ("back",  "left",  "Straight_Back",  "Straight_Left"),
            "back_right":  ("back",  "right", "Straight_Back",  "Straight_Right"),
        }

        def hits_corner(rail, box):
            x1, x2, y1, y2 = box
            rx1, rx2, ry1, ry2 = rail_bounds_2d(rail)
            return rx1 < x2 and rx2 > x1 and ry1 < y2 and ry2 > y1

        for corner_name, (s1, s2, label1, label2) in corner_directions.items():
            if corner_name in corner_connections:
                continue
            box = corner_boxes[corner_name]
            has_s1 = any(hits_corner(r, box) for r in final_rails_by_side.get(s1, []))
            has_s2 = any(hits_corner(r, box) for r in final_rails_by_side.get(s2, []))
            if has_s1 and has_s2:
                corner_connections[corner_name] = "45connect"
            elif has_s1:
                corner_connections[corner_name] = label1
            elif has_s2:
                corner_connections[corner_name] = label2
            else:
                corner_connections[corner_name] = None

        self.corner_connections = corner_connections

        front_final_rails = final_rails_by_side["front"]
        back_final_rails = final_rails_by_side["back"]
        left_final_rails = final_rails_by_side["left"]
        right_final_rails = final_rails_by_side["right"]


        print(corner_connections)

        self.rails=front_final_rails+ back_final_rails+ left_final_rails+ right_final_rails
        for rails in (front_final_rails, back_final_rails, left_final_rails, right_final_rails):
            for rail in list(rails):
                self.rails.append(
                    Box(
                        Point(rail.top_left.x, rail.top_left.y),
                        Point(rail.bottom_right.x, rail.bottom_right.y),
                        rail.height,
                        self.middle_handrail_Z,
                        "midrail",
                    )
                )


        """
        for post in front_hand_rails:
            print(post)
        for post in left_hand_rails:  
            print(post)
        for post in right_hand_rails:
            print(post)
        for post in back_hand_rails:
            print(post)
        """
        #input("Press Enter to continue...")

        # deckin

        # for deck in decking, create, last one
        print(front_hand_rails)
        print("LIIBBERTY")



        
        #final_posts.extend(even_more_extra_posts)
        #final_posts.extend
        for post in even_more_extra_posts:
            if post.id == "beam_post":
                self.final_posts.append(post)

        #final_posts.extend(extra_post)
        self.final_posts.extend(front_posts)
        self.final_posts.extend(back_posts)
        self.final_posts.extend(left_posts)
        self.final_posts.extend(right_posts)

        # changes to joist from posts

        # hand rails

        # compute all and compare changes


        self.deck_final.extend(self.frame)
        self.deck_final.extend(self.joist)
        self.deck_final.extend(self.final_posts)

        self.deck_final.extend(self.rails)


        self.deck_final.extend(self.beam_boxes)
        self.deck_final.extend(self.cleats)
        
        for i in range(len(self.deck_final)):
            print(self.deck_final[i])
            self.make_block(self.deck_final[i])

        #self.draw_parts(self.deck_final)
        print(self.design_mat_list)
        print("Total cleat distance:", self.total_cleat_dist)

        if self.deck_ramp == True:
            self.build_da_ramp(self.deck_final)

        if self.deck_stairs == True:
            self.build_da_stairs(self.deck_final)

        #print(frame)
    
    def build_da_stairs(self, deck_final):
        print("STAIRS IS RUNNING")
        self.stair_final = []
        dir_order = ["-y", "x", "+y", "-x"]

        for stair_tag, stair_cfg in self.stairs_config_list.items():
            width = stair_cfg["Stair_width"]
            connection_side = stair_cfg["Stair_connection_side"]
            stair_drop = stair_cfg.get("Stair_connection_drop", self.deck_height_to_door)

            # Match posts for this specific stair (fallback to all "Stair" posts)
            stair_posts = [b for b in deck_final if stair_tag in (b.id or "")]
            if len(stair_posts) < 2:
                stair_posts = [b for b in deck_final if "Stair" in (b.id or "")]
            if len(stair_posts) < 2:
                continue

            p1, p2 = stair_posts[0], stair_posts[1]

            if p1.top_left.x == p2.top_left.x:
                if p1.top_left.y < p2.top_left.y:
                    p1, p2 = p2, p1
                if connection_side == "Right":
                    anchor_x, anchor_y = p2.top_left.x, p2.top_left.y
                else:  # Left
                    anchor_x, anchor_y = p1.bottom_right.x, p1.bottom_right.y
            elif p1.top_left.y == p2.top_left.y:
                if p1.top_left.x > p2.top_left.x:
                    p1, p2 = p2, p1
                if connection_side == "Front":
                    anchor_x, anchor_y = p1.top_right.x, p1.top_right.y
                else:  # Back
                    anchor_x, anchor_y = p2.bottom_right.x, p2.bottom_right.y
            else:
                continue

            movin_dir = {
                "Front": "-y",
                "Back": "+y",
                "Right": "x",
                "Left": "-x",
            }[connection_side]

            rot_steps = {"-y": 0, "x": 1, "+y": 2, "-x": 3}[movin_dir]

            def transform_point(pt):
                x, y = pt.x, pt.y
                if movin_dir == "-y":
                    rx, ry = x, y
                elif movin_dir == "x":
                    rx, ry = -y, x
                elif movin_dir == "+y":
                    rx, ry = -x, -y
                elif movin_dir == "-x":
                    rx, ry = y, -x
                return Point(anchor_x + rx, anchor_y + ry)

            def transform_box(box):
                corners = [box.top_left, box.top_right, box.bottom_left, box.bottom_right]
                pts = [transform_point(pt) for pt in corners]
                xs = [pt.x for pt in pts]
                ys = [pt.y for pt in pts]
                tl, br = Point(min(xs), max(ys)), Point(max(xs), min(ys))

                if isinstance(box, Complex_post):
                    new_dir = dir_order[(dir_order.index(box.direction) + rot_steps) % 4]
                    return Complex_post(
                        tl, br, box.height, box.z, box.id,
                        box.ending, box.angle_top, new_dir
                    )
                if isinstance(box, Complex_Box):
                    new_dir = dir_order[(dir_order.index(box.direction) + rot_steps) % 4]
                    return Complex_Box(
                        tl, br, box.height, box.z, box.id,
                        box.angle_front, box.angle_back, new_dir
                    )
                return Box(tl, br, box.height, box.z, box.id)

            stair_obj = Stair(width, stair_drop, name=stair_tag, post_width=self.post_width)
            self.stair_final.extend(transform_box(part) for part in stair_obj.get_parts())

        for block in self.stair_final:
            self.make_block(block)

        self.draw_parts(self.stair_final)


        




















    def build_da_ramp(self, deck_final):
        print("RAMPING IS RUNNIG")
        ramp_posts = [box for box in deck_final if "Ramp" in box.id]
        if len(ramp_posts) < 2:
            return
        
        ramp_post1 = ramp_posts[0]
        ramp_post2 = ramp_posts[1]
        self.ramp_final = []

        if ramp_post1.top_left.x == ramp_post2.top_left.x:
            print("Ramp posts are aligned on x")
            if ramp_post1.top_left.y < ramp_post2.top_left.y:
                print("Ramp post 1 is below ramp post 2; swapping")
                ramp_post1, ramp_post2 = ramp_post2, ramp_post1

            if (self.ramp_connection_side == "Right"):
                anchor_x = ramp_post2.top_left.x
                anchor_y = ramp_post2.top_left.y
            else: # left
                anchor_x = ramp_post1.bottom_right.x
                anchor_y = ramp_post1.bottom_right.y
                

        elif ramp_post1.top_left.y == ramp_post2.top_left.y:
            print("Ramp posts are aligned on y")
            if ramp_post1.top_left.x > ramp_post2.top_left.x:
                print("Ramp post 1 is to the right of ramp post 2; swapping")
                ramp_post1, ramp_post2 = ramp_post2, ramp_post1

            if (self.ramp_connection_side == "Front"):
                anchor_x = ramp_post1.top_right.x
                anchor_y = ramp_post1.top_right.y
            else: # back
                anchor_x = ramp_post2.bottom_right.x
                anchor_y = ramp_post2.bottom_right.y
        

        pre_frame_cal={}
        # size, slope/flat, angles,
        flat_lookup="LAN", "TL", "TR", "UTURNL", "UTURNR"
        prev_key = None

        for i, obj in enumerate(self.ramp_description):

            prev = self.ramp_description[i - 1] if i > 0 else "First"
            next = self.ramp_description[i + 1] if i + 1 < len(self.ramp_description) else "Last"

            key = None

            if "LAN" in obj:
                key = "LAN_" + str(i)
                pre_frame_cal[key] = {"size": 48, "slope": "Flat", "angle": "NA"}

            if "TL" in obj:
                key = "TL_" + str(i)
                pre_frame_cal[key] = {"size": 48, "slope": "Flat", "angle": "NA"}

            if "TR" in obj:
                key = "TR_" + str(i)
                pre_frame_cal[key] = {"size": 48, "slope": "Flat", "angle": "NA"}

            if "UTURNL" in obj:
                key = "UTURNL_" + str(i)
                pre_frame_cal[key] = {"size": 106.5, "slope": "Flat", "angle": "NA"}

            if "UTURNR" in obj:
                key = "UTURNR_" + str(i)
                pre_frame_cal[key] = {"size": 106.5 , "slope": "Flat", "angle": "NA"}

            # sloped
            if "ft" in obj or "in" in obj:
                if "ft" in obj:
                    num = float(obj.replace("ft", "")) * 12
                else:
                    num = float(obj.replace("in", ""))

                ang = "NA"
                prev_is_flat = prev_key is not None and pre_frame_cal[prev_key]["slope"] == "Flat"
                if prev == "First" or prev_is_flat:
                    ang = "FA"

                if next in flat_lookup:
                    if ang == "FA":
                        ang = "FABA"
                    else:
                        ang = "BA"

                key = "Box_" + str(i)
                pre_frame_cal[key] = {"size": num, "slope": "Slope", "angle": ang}

            if key is not None:
                prev_key = key

        frames = []

        #turns = ["TL","TR","UTURNL","UTURNR"]
        directions = ["-y", "x","+y","-x"]
        direction_key=0
        local_ramp_anchor_x = 0
        local_ramp_anchor_y = 0
        w = 48  # ramp_width

        tl_offsets = {
            "-y": (-w, 0),
            "x":  (0, 0),
            "+y": (w, 0),
            "-x": (-w, -w),
        }
        tr_offsets = {
            "-y": (w, 0),
            "x":  (0, -w),
            "+y": (-w, 0),
            "-x": (0, 0),
        }

        w = 48  # ramp_width
        z=0
        pw = self.post_width  # 3.5

        for key, dicts in pre_frame_cal.items():
            direct = directions[direction_key]
            prefix = key.split("_", 1)[0]
            size = dicts["size"]
            angle = dicts["angle"]
            slope = dicts["slope"]

            # Pre-frame shift: align 106.5" box flush with outside of incoming outer post
            if prefix == "UTURNL":
                if direct == "-y":
                    local_ramp_anchor_x -= pw
                    local_ramp_anchor_y -= w
                elif direct == "x":
                    local_ramp_anchor_x += w
                    local_ramp_anchor_y -= pw
                elif direct == "+y":
                    local_ramp_anchor_x += pw
                    local_ramp_anchor_y += w
                elif direct == "-x":
                    local_ramp_anchor_x -= w
                    local_ramp_anchor_y += pw
                direction_key = (direction_key + 1) % 4
            elif prefix == "UTURNR":
                if direct == "-y":
                    local_ramp_anchor_x += w + pw
                elif direct == "x":
                    local_ramp_anchor_y += w + pw
                elif direct == "+y":
                    local_ramp_anchor_x -= w + pw
                elif direct == "-x":
                    local_ramp_anchor_y -= w + pw
                direction_key = (direction_key - 1) % 4

            direct = directions[direction_key]
            frame = Frame(
                Point(local_ramp_anchor_x, local_ramp_anchor_y),
                size, direct, angle, self.ramp_slope, w, z, slope, self.deck_height_to_door, key
            )
            frames.append(frame)

            z -= frame.get_drop()
            step = frame.get_run()

            # Post-frame shift: place outgoing 48" ramp flush against the shared center post
            if prefix not in ("TL", "TR", "UTURNL", "UTURNR"):
                if direct == "-y":
                    local_ramp_anchor_y -= step
                elif direct == "x":
                    local_ramp_anchor_x += step
                elif direct == "+y":
                    local_ramp_anchor_y += step
                elif direct == "-x":
                    local_ramp_anchor_x -= step
            elif prefix == "TL":
                if direct == "-y":
                    local_ramp_anchor_x += w
                    local_ramp_anchor_y -= step
                elif direct == "x":
                    local_ramp_anchor_x += step
                    local_ramp_anchor_y += w
                elif direct == "+y":
                    local_ramp_anchor_x -= w
                    local_ramp_anchor_y += step
                elif direct == "-x":
                    local_ramp_anchor_x -= step
                    local_ramp_anchor_y -= w
                direction_key = (direction_key + 1) % 4
            elif prefix == "UTURNL":
                s = step - pw  # 103.0: leaves 3.5" for outgoing outer post
                if direct == "-y":
                    local_ramp_anchor_x += w
                    local_ramp_anchor_y -= s
                elif direct == "x":
                    local_ramp_anchor_x += s
                    local_ramp_anchor_y += w
                elif direct == "+y":
                    local_ramp_anchor_x -= w
                    local_ramp_anchor_y += s
                elif direct == "-x":
                    local_ramp_anchor_x -= s
                    local_ramp_anchor_y -= w
                direction_key = (direction_key + 1) % 4
            elif prefix == "TR":
                direction_key = (direction_key - 1) % 4
            elif prefix == "UTURNR":
                shift = step - w - pw  # 55.0: lands flush on shared center post
                if direct == "-y":
                    local_ramp_anchor_y -= shift
                elif direct == "x":
                    local_ramp_anchor_x += shift
                elif direct == "+y":
                    local_ramp_anchor_y += shift
                elif direct == "-x":
                    local_ramp_anchor_x -= shift
                direction_key = (direction_key - 1) % 4



        # anchor_x
        # anchor_y
        movin_dir = ""
        if self.ramp_connection_side == "Right":
            movin_dir = "x"
        elif self.ramp_connection_side == "Left":
            movin_dir = "-x"
        elif self.ramp_connection_side == "Front":
            movin_dir = "-y"   # Front is at y = -deck_length, so outward is -y
        elif self.ramp_connection_side == "Back":
            movin_dir = "+y"   # Back is at y = 0, so outward is +y

        def transform_point(pt):
            x, y = pt.x, pt.y
            if movin_dir == "-y":
                rx, ry = x, y
            elif movin_dir in ("x", "+x"):
                rx, ry = -y, x
            elif movin_dir in ("y", "+y"):
                rx, ry = -x, -y
            elif movin_dir == "-x":
                rx, ry = y, -x
            else:
                raise ValueError(f"Unsupported movin_dir: {movin_dir!r}")
            return Point(anchor_x + rx, anchor_y + ry)
        dir_order = ["-y", "x", "+y", "-x"]
        rot_steps = {"-y": 0, "x": 1, "+x": 1, "+y": 2, "y": 2, "-x": 3}[movin_dir]
        def transform_box(box):
            corners = [box.top_left, box.top_right, box.bottom_left, box.bottom_right]
            pts = [transform_point(pt) for pt in corners]
            xs = [pt.x for pt in pts]
            ys = [pt.y for pt in pts]
            tl, br = Point(min(xs), max(ys)), Point(max(xs), min(ys))

            if isinstance(box, Complex_post):
                new_dir = dir_order[(dir_order.index(box.direction) + rot_steps) % 4]
                return Complex_post(
                    tl, br, box.height, box.z, box.id,
                    box.ending, box.angle_top, new_dir
                )
            if isinstance(box, Complex_Box):
                new_dir = dir_order[(dir_order.index(box.direction) + rot_steps) % 4]
                return Complex_Box(
                    tl, br, box.height, box.z, box.id,
                    box.angle_front, box.angle_back, new_dir
                )
            return Box(tl, br, box.height, box.z, box.id)

        for frame in frames:
            self.ramp_final.extend(transform_box(part) for part in frame.get_parts())


        #self.ramp_final.extend(ramp_posts)

        for block in self.ramp_final:
            print(block)
            #input("Press Enter to continue...")
            self.make_block(block)

        self.draw_parts(self.ramp_final)

        

        #top_left = Point(anchor_x, anchor_y)
        #first_frame = frame(top_left, self.ramp_connection_side, "slope")

        #self.ramp_final.extend(first_frame.get_parts())
        

            
        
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
        post_bottom_z = (post.z - post.height) * scale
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
        post_bottom_z = (post.z - post.height) * scale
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
    def _make_angled_post(self, width, depth, height, angle_top, direction):
        """Creates a vertical post (in mm) with its top face sloped downward in `direction`."""
        is_y_axis = direction in ("-y", "+y", "y")
        run = depth if is_y_axis else width
        thickness = width if is_y_axis else depth

        dz = run * math.tan(math.radians(angle_top))

        # High coordinate is uphill for -y and -x; low coordinate is uphill for +y and +x
        if direction in ("-y", "-x"):
            z_low = height - dz
            z_high = height
        else:
            z_low = height
            z_high = height - dz

        if is_y_axis:
            pts = [
                App.Vector(0, 0, 0),
                App.Vector(0, run, 0),
                App.Vector(0, run, z_high),
                App.Vector(0, 0, z_low),
            ]
            face = Part.Face(Part.makePolygon(pts + [pts[0]]))
            return face.extrude(App.Vector(thickness, 0, 0))
        else:
            pts = [
                App.Vector(0, 0, 0),
                App.Vector(run, 0, 0),
                App.Vector(run, 0, z_high),
                App.Vector(0, 0, z_low),
            ]
            face = Part.Face(Part.makePolygon(pts + [pts[0]]))
            return face.extrude(App.Vector(0, thickness, 0))
        
    def _make_angled_box(self, width, depth, height, angle_front, angle_back, direction):
        """Creates a box (in mm) with plumb/miter angles (in degrees) on the front and back ends."""
        angle_back = -angle_back  # flip back bevel direction

        dx_f = height * math.tan(math.radians(abs(angle_front)))
        dx_b = height * math.tan(math.radians(abs(angle_back)))

        # Build 2D side profile in (length, z) then extrude by thickness
        is_y_axis = direction in ("-y", "+y")
        length = depth if is_y_axis else width
        thickness = width if is_y_axis else depth

        # For "-y" and "-x", front is at the high coordinate (length) and back is at 0
        if direction in ("-y", "-x"):
            a_low, a_high = angle_back, angle_front
            d_low, d_high = dx_b, dx_f
        else:
            a_low, a_high = angle_front, angle_back
            d_low, d_high = dx_f, dx_b

        low_bot  = d_low if a_low > 0 else 0.0
        low_top  = 0.0   if a_low > 0 else d_low
        high_bot = length - d_high if a_high > 0 else length
        high_top = length          if a_high > 0 else length - d_high

        if is_y_axis:
            pts = [
                App.Vector(0, low_bot, 0),
                App.Vector(0, high_bot, 0),
                App.Vector(0, high_top, height),
                App.Vector(0, low_top, height),
            ]
            face = Part.Face(Part.makePolygon(pts + [pts[0]]))
            return face.extrude(App.Vector(thickness, 0, 0))
        else:
            pts = [
                App.Vector(low_bot, 0, 0),
                App.Vector(high_bot, 0, 0),
                App.Vector(high_top, 0, height),
                App.Vector(low_top, 0, height),
            ]
            face = Part.Face(Part.makePolygon(pts + [pts[0]]))
            return face.extrude(App.Vector(0, thickness, 0))

    def make_block(self, box, is_deck_board=False):

        
        self.design_mat_list_add(box)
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

        
        if isinstance(box, Complex_Box) and (box.angle_front or box.angle_back):
            block = self._make_angled_box(
                width,
                depth,
                height,
                box.angle_front,
                box.angle_back,
                box.direction,
            )
        elif isinstance(box, Complex_post) and box.angle_top:
            block = self._make_angled_post(
                width,
                depth,
                height,
                box.angle_top,
                box.direction,
            )
        else:
            block = Part.makeBox(width, depth, height)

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
                block.translate(FreeCAD.Vector(x_min, y_min, z - height))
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
                if isinstance(box, Complex_Box) and (box.angle_front or box.angle_back):
                    slope = box.angle_front or box.angle_back
                    top_z = z + height

                    if box.direction in ("x", "+x"):
                        pivot = App.Vector(x_min, y_min, top_z)
                        axis = App.Vector(0, 1, 0)
                    elif box.direction == "-x":
                        pivot = App.Vector(x_min + width, y_min, top_z)
                        axis = App.Vector(0, -1, 0)
                    elif box.direction in ("y", "+y"):
                        pivot = App.Vector(x_min, y_min, top_z)
                        axis = App.Vector(-1, 0, 0)
                    elif box.direction == "-y":
                        pivot = App.Vector(x_min, y_min + depth, top_z)
                        axis = App.Vector(1, 0, 0)

                    block.rotate(pivot, axis, slope)
                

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
      "pavers_house": False,
      "No_handrail_side": [],
      "decking_orientation": "Length"
      }

big_ramp = {
    "Description": [
    "8ft", "TL",    # -y -> x
    "8ft", "TL",    # x  -> +y
    "8ft", "TL",    # +y -> -x
    "16ft", "TL",   # -x -> -y
    "8ft", "LAN",   # straight landing
    "8ft", "TR",    # -y -> -x
    "12ft", "TR",   # -x -> +y
    "8ft", "TR",    # +y -> x
    "4ft", "TR",    # x  -> -y
    "4ft"
    ],
    "Slope": 5,
    "Ramp_connection_side": "Right",
    "Ramp_connection_corner": "Right_Front",
    "Ramp_connection_offset": 30
}
Ramp={
        "Description": ["8ft","TL","12ft","TR","12ft","UTURNR","70in","TL","8ft","UTURNL","4ft"],
        "Slope": 5,
        "Ramp_connection_side": "Left",
        "Ramp_connection_corner": "Left_Front",
        "Ramp_connection_offset": 15
    }

Ramp={
        "Description": ["8ft","TR","12ft","LAN","8ft"],
        "Slope": 5,
        "Ramp_connection_side": "Front",
        "Ramp_connection_corner": "Front_Right",
        "Ramp_connection_offset": 24
    }

stairs = {
    "Stair1": {
        "Stair_width": 36,
        "Stair_connection_side": "Front",
        "Stair_connection_corner": "Front_Right",
        "Stair_connection_offset": 15,
        "Stair_connection_drop": 32 
    },
    "Stair2": {
            "Stair_width": 36,
            "Stair_connection_side": "Back",
            "Stair_connection_corner": "Back_Left",
            "Stair_connection_offset": 40,
            "Stair_connection_drop": 32
        },
}
#stairs ={} ##############################
"""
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
"""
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
     "No_handrail_side": [],#["Front","Right"],
      "decking_orientation": "Width"
      }
deck3={"Length":"96",
      "Width": "96",
      "height_to_door": "30",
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

main=Main(deck3,None,stairs)

timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
for obj in doc.Objects:
    if hasattr(obj, "Visibility"):
        obj.Visibility = True
    if getattr(obj, "ViewObject", None) is not None:
        obj.ViewObject.Visibility = True

doc.recompute()

file_path = (
    rf"C:\Users\weshu\OneDrive\Desktop\IMPACT 2026"
    rf"\Deck_{timestamp}.FCStd"
)
import zipfile

doc.recompute()
doc.saveAs(file_path)

# Build a minimal GuiDocument.xml so FreeCAD opens everything visible
vp_entries = []
for obj in doc.Objects:
    vp_entries.append(
        f'    <ViewProvider name="{obj.Name}" expanded="0">\n'
        f'      <Properties Count="1">\n'
        f'        <Property name="Visibility" type="App::PropertyBool">\n'
        f'          <Bool value="true"/>\n'
        f'        </Property>\n'
        f'      </Properties>\n'
        f'    </ViewProvider>'
    )

gui_xml = (
    "<?xml version='1.0' encoding='utf-8'?>\n"
    '<Document SchemaVersion="1">\n'
    f'  <ViewProviderData Count="{len(vp_entries)}">\n'
    + "\n".join(vp_entries) + "\n"
    '  </ViewProviderData>\n'
    '</Document>\n'
)

with zipfile.ZipFile(file_path, "a", zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("GuiDocument.xml", gui_xml)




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




