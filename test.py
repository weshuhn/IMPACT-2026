import math
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np


def calculate_and_draw_stringer(
    total_rise, target_riser=7.5, tread_run=10.0, board_width=11.25
):
    """Calculates stair stringer dimensions and plots a 2D cutting diagram.

    Args:
        total_rise (float): Total vertical height from lower floor to upper
          floor (inches).
        target_riser (float): Ideal height of each step (inches). Standard is
          ~7.5".
        tread_run (float): Depth of each horizontal step (inches). Standard is
          10" - 11".
        board_width (float): Actual width of lumber (e.g., 2x12 is 11.25"
          wide).
    """
    # 1. Calculate Riser Count and Exact Riser Height
    num_risers = round(total_rise / target_riser)
    actual_riser = total_rise / num_risers

    # Number of treads is 1 less than risers (assuming top step mounts flush below upper floor)
    num_treads = num_risers - 1
    total_run = num_treads * tread_run

    # 2. Calculate Stringer Geometry & Framing Square Angles
    stringer_angle_rad = math.atan(actual_riser / tread_run)
    stringer_angle_deg = math.degrees(stringer_angle_rad)

    # Diagonal distance from top nose to bottom heel
    total_diagonal = math.hypot(total_rise, total_run)

    # Check minimum remaining wood (throat depth) after cutting notches
    notch_depth = actual_riser * math.cos(stringer_angle_rad)
    throat_depth = board_width - notch_depth

    # 3. Print Results to Console
    print("=" * 45)
    print("       STAIR STRINGER CALCULATIONS")
    print("=" * 45)
    print(f"Total Rise:          {total_rise:.2f} in")
    print(f"Total Run:           {total_run:.2f} in")
    print(f"Number of Risers:    {num_risers}")
    print(f"Number of Treads:    {num_treads}")
    print(f"Exact Riser Height:  {actual_riser:.3f} in")
    print(f"Tread Run (Depth):   {tread_run:.3f} in")
    print(f"Stringer Pitch:      {stringer_angle_deg:.2f}°")
    print(f"Min Board Length:    {total_diagonal / 12:.2f} ft (buy next size up)")
    print(
        f"Throat Depth:        {throat_depth:.2f} in (Min recommended: 3.5\" - 5.0\")"
    )
    print("=" * 45)

    # 4. Build Step Coordinates for Plotting
    # Start at bottom-left (0, 0) and step up to the right
    step_x = [0]
    step_y = [0]

    curr_x, curr_y = 0.0, 0.0
    for i in range(num_risers):
        # Go up (Riser)
        curr_y += actual_riser
        step_x.append(curr_x)
        step_y.append(curr_y)

        # Go right (Tread) - except on the final top riser
        if i < num_treads:
            curr_x += tread_run
            step_x.append(curr_x)
            step_y.append(curr_y)

    # 5. Calculate the Bottom Edge of the Lumber Board
    # The outer tips of the steps sit along the top edge of the uncut board.
    # Top edge vector direction: (tread_run, actual_riser)
    hyp = math.hypot(tread_run, actual_riser)
    # Unit normal pointing down/right perpendicular to the board edge
    nx = actual_riser / hyp
    ny = -tread_run / hyp

    # Bottom-left corner (where board meets bottom floor at y=0)
    # Line equation from top-left peak (0, actual_riser) shifted by board_width along normal:
    top_peak_x, top_peak_y = 0.0, actual_riser
    shifted_x = top_peak_x + board_width * nx
    shifted_y = top_peak_y + board_width * ny

    # Slope of the board
    slope = actual_riser / tread_run

    # Bottom floor intersection (y = 0)
    bottom_foot_x = shifted_x - (shifted_y / slope)
    bottom_foot_y = 0.0

    # Top plumb cut intersection (x = total_run)
    top_plumb_x = total_run
    top_plumb_y = shifted_y + slope * (total_run - shifted_x)

    # Combine coordinates to form the closed polygon of the cut stringer
    poly_x = step_x + [top_plumb_x, bottom_foot_x, 0]
    poly_y = step_y + [top_plumb_y, bottom_foot_y, 0]

    # 6. Draw the Diagram using Matplotlib
    fig, ax = plt.subplots(figsize=(12, 7))

    # Plot the cut wooden stringer polygon
    stringer_poly = patches.Polygon(
        list(zip(poly_x, poly_y)),
        closed=True,
        facecolor="#DEB887",  # Burlywood / lumber color
        edgecolor="#5C3A21",  # Dark wood border
        linewidth=2,
        label="Cut Stringer (2x12)",
    )
    ax.add_patch(stringer_poly)

    # Plot dashed line showing the original uncut top edge of the board
    ax.plot(
        [0, total_run],
        [actual_riser, total_rise + actual_riser],
        linestyle="--",
        color="gray",
        alpha=0.7,
        label="Uncut Board Top Edge",
    )

    # Annotate the first Riser and Tread
    ax.annotate(
        f'Riser: {actual_riser:.2f}"',
        xy=(0, actual_riser / 2),
        xytext=(-12, actual_riser / 2),
        arrowprops=dict(arrowstyle="->", color="red"),
        color="red",
        fontweight="bold",
        va="center",
    )

    if num_treads > 0:
        ax.annotate(
            f'Tread: {tread_run:.2f}"',
            xy=(tread_run / 2, actual_riser),
            xytext=(tread_run / 2, actual_riser + 5),
            arrowprops=dict(arrowstyle="->", color="blue"),
            color="blue",
            fontweight="bold",
            ha="center",
        )

    # Draw Floor & Upper Landing Reference Lines
    ax.axhline(0, color="black", linewidth=2)
    ax.text(
        total_run * 0.5, -3.5, "Lower Floor Level", ha="center", fontsize=10
    )

    ax.plot(
        [total_run, total_run + 12],
        [total_rise, total_rise],
        color="black",
        linewidth=2,
    )
    ax.text(
        total_run + 6, total_rise + 1.5, "Upper Landing", ha="center", fontsize=10
    )

    # Add Summary Text Box on the Chart
    info_text = (
        f"Total Rise: {total_rise:.1f}\"\n"
        f"Total Run: {total_run:.1f}\"\n"
        f"Steps: {num_risers} Risers / {num_treads} Treads\n"
        f"Pitch Angle: {stringer_angle_deg:.1f}°\n"
        f"Throat Depth: {throat_depth:.2f}\""
    )
    ax.text(
        0.03,
        0.95,
        info_text,
        transform=ax.transAxes,
        fontsize=10,
        verticalalignment="top",
        bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.8),
    )

    # Formatting the plot
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-15, total_run + 18)
    ax.set_ylim(-8, total_rise + 15)
    ax.set_xlabel("Horizontal Run (inches)")
    ax.set_ylabel("Vertical Rise (inches)")
    ax.set_title("Stair Stringer Layout & Cutting Diagram", fontsize=14, fontweight="bold")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="lower right")

    plt.tight_layout()
    plt.show()


# --- Example Usage ---
if __name__ == "__main__":
    # Example: 42 inches total rise (e.g., a deck), 10-inch treads, standard 2x12 lumber (11.25" actual)
    calculate_and_draw_stringer(
        total_rise=42.0,
        target_riser=7.5,
        tread_run=10.0,
        board_width=11.25,
    )